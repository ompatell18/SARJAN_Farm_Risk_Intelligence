# Database schema (Flyway `V1__baseline_schema.sql`)

PostgreSQL 18 with PostGIS 3.6. Five tables, no others.

**CRS:** every geometry is **EPSG:4326 (WGS 84), longitude/latitude axis order**, enforced by the column
types `geometry(MultiPolygon,4326)` / `geometry(Point,4326)`. Areas are geodesic
(`ST_Area(geom::geography)`, on the WGS 84 spheroid), stored in hectares; areas are never computed in degrees.

## ER diagram

```mermaid
erDiagram
    parcels ||--o{ loan_applications : "parcel_ref"
    parcels ||--o{ assessments : "parcel_ref"
    loan_applications ||--o{ assessments : "loan_application_ref (nullable)"
    assessments ||--o| officer_decisions : "assessment_ref (unique)"
    loan_applications ||--o| officer_decisions : "loan_application_ref (unique)"

    parcels {
        bigint id PK
        varchar parcel_id UK "business id"
        geometry boundary "MultiPolygon 4326, valid"
        geometry centroid "Point 4326"
        numeric geodesic_area_ha
        numeric recorded_area_ha "lender-recorded, optional"
        varchar state_name
        varchar district_name
        varchar village_name
        varchar soil_type
        timestamptz created_at
        timestamptz updated_at
    }
    loan_applications {
        bigint id PK
        uuid application_id UK
        bigint parcel_ref FK
        numeric loan_amount_inr
        numeric scale_of_finance_inr_ha
        numeric loan_to_sof_ratio
        varchar financed_crop
        varchar financed_season
        varchar status "workflow only"
        timestamptz created_at
        timestamptz updated_at
    }
    assessments {
        bigint id PK
        uuid assessment_id UK
        bigint loan_application_ref FK
        bigint parcel_ref FK
        varchar status
        varchar error_code
        numeric risk_probability
        smallint risk_score
        varchar risk_band
        varchar model_version
        boolean uses_synthetic_data
        varchar engine_assessment_id
        jsonb engine_response "complete engine response"
        varchar idempotency_key UK
        char request_fingerprint
        timestamptz created_at
    }
    officer_decisions {
        bigint id PK
        uuid decision_id UK
        bigint assessment_ref FK
        bigint loan_application_ref FK
        varchar decision
        boolean is_override
        varchar override_reason
        varchar comments
        varchar officer_id "unverified until Keycloak"
        boolean officer_verified
        timestamptz decided_at
    }
    audit_events {
        bigint id PK
        uuid event_id UK
        varchar event_type
        varchar entity_type
        varchar entity_id
        varchar actor_id
        boolean actor_verified
        varchar request_id
        jsonb details
        timestamptz occurred_at
    }
```

Internal surrogate keys (`id`, identity) are used for foreign keys; public identifiers are `parcel_id`
(business id, also what the engine knows) and UUIDs (`application_id`, `assessment_id`, `decision_id`).

## Rules enforced by the database

| Table | Constraint | Rule |
|---|---|---|
| parcels | `uq_parcels_parcel_id`, `ck_parcels_parcel_id_format` | unique, safe character set |
| parcels | `ck_parcels_boundary_valid` | `ST_IsValid(boundary) AND NOT ST_IsEmpty(boundary)` |
| parcels | column type | MultiPolygon, SRID 4326 only |
| parcels | `ck_parcels_soil_type` | one of the engine's soil types |
| loan_applications | `ck_loan_applications_status` | `ASSESSED`, `ASSESSMENT_INCOMPLETE`, `ASSESSMENT_FAILED`, `DECISION_RECORDED`: **no approved/rejected state exists** |
| loan_applications | amount/ratio/SOF/season checks | amount > 0, ratio in (0, 5], at least one of ratio / SOF, season format |
| assessments | `ck_assessments_score_only_when_completed` | probability, score, band (and model version) exist **if and only if** status = COMPLETED |
| assessments | `ck_assessments_error_code` | error code present exactly when status ≠ COMPLETED |
| assessments | probability [0,1], score [0,100], band ∈ Low/Medium/High, JSONB is an object | |
| assessments | `uq_assessments_idempotency_key` | duplicate protection for retried POSTs |
| officer_decisions | `uq_…_assessment`, `uq_…_application` | at most one decision per assessment and per application |
| officer_decisions | `ck_officer_decisions_override` | an override must have a non-blank reason |
| officer_decisions | `ck_officer_decisions_comments` | comments required |
| audit_events | triggers `trg_audit_events_append_only`, `trg_audit_events_no_truncate` | UPDATE, DELETE and TRUNCATE are refused |
| all FKs | `ON DELETE RESTRICT` | history cannot be orphaned |

## Indexes

GIST on `parcels.boundary`; B-tree on `parcels.district_name`, `loan_applications(parcel_ref)`,
`loan_applications(status)`, `assessments(parcel_ref, created_at desc)`, `assessments(loan_application_ref)`,
`assessments(status, created_at desc)`, `assessments(risk_band)`, `assessments(created_at desc)`,
`audit_events(entity_type, entity_id, occurred_at)`, `audit_events(event_type, occurred_at)`; plus the
unique indexes behind the unique constraints.

## The stored engine response

`assessments.engine_response` is the complete engine body (indicators, prediction, SHAP values and
contributors, reason codes, provenance, missing/imputed values, issues/warnings, limitations, disclaimers,
the engine's own `assessment_id`, `storage`, `processing_ms`). JSONB stores the parsed JSON value: content
and numeric values are preserved exactly, but whitespace and object key order are not (JSONB normalizes
them). The integration tests compare it with the engine's body using JSONB equality.

## Why these tables and no more

Indicator values, SHAP values, reason codes and provenance stay inside the JSONB document instead of
separate tables: they are owned and versioned by the engine, and normalizing them in Java would duplicate
the engine's data model. Only the fields needed for filtering are copied into columns.

## Phase 7 additions

`officer_decisions.officer_username`, `officer_decisions.officer_roles`, `audit_events.actor_roles`,
`audit_events.outcome` and audit event type `ACCESS_DENIED` (migration V2). `officer_id` / `actor_id` hold the
Keycloak subject (`sub`) for rows written since Phase 7. See
[../06-security/08_limitations_and_production_checklist.md](../06-security/08_limitations_and_production_checklist.md).
