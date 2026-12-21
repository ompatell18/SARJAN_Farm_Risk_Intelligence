# Architecture — Kshetrapal Farm Risk Intelligence

## HLD — system components

```mermaid
flowchart LR
  user([Loan officer / Credit mgr / Analyst / Admin])
  subgraph Edge["Public edge (nginx)"]
    web["Web app<br/>React 19 + MapLibre + keycloak-js<br/>serves /, /api/*, /auth/*"]
  end
  subgraph Internal["Internal network"]
    api["Core API<br/>Spring Boot 3 (Java 21)<br/>JWT-protected"]
    eng["AI / Geo Engine<br/>FastAPI (Python)<br/>XGBoost + SHAP + NDVI"]
    kc["Keycloak 26<br/>realm: kshetrapal"]
    pg[("PostgreSQL 18<br/>+ PostGIS")]
    rds[("Redis 7<br/>rate-limit store")]
  end
  openai[["OpenAI API<br/>(narrative, optional)"]]
  rasters[["NDVI rasters +<br/>markets/roads GeoJSON"]]

  user --> web
  web -- "/api/*" --> api
  web -- "/auth/* (OIDC)" --> kc
  api -- JWT verify (JWKS) --> kc
  api -- HTTP --> eng
  api -- JDBC --> pg
  api -- rate-limit --> rds
  eng -- read artifacts + layers --> rasters
  eng -- optional --> openai
```

## LLD — "wow" flow: create assessment + explain

```mermaid
sequenceDiagram
  actor Officer
  participant Web as Web (React)
  participant KC as Keycloak
  participant API as Core API
  participant DB as PostgreSQL
  participant Eng as AI/Geo Engine
  participant OAI as OpenAI

  Officer->>Web: Open "New assessment", pick parcel + loan terms
  Web->>KC: OIDC login (if needed)
  KC-->>Web: JWT (roles)
  Web->>API: POST /api/v1/assessments<br/>Idempotency-Key: <uuid>
  API->>KC: Validate JWT (JWKS, audience)
  API->>DB: SELECT parcel; check idempotency_key
  API->>Eng: POST /api/v1/assessment/farm<br/>{parcel GeoJSON, season, crop, loan}
  Eng->>Eng: IndicatorEngine<br/>(synthetic + NDVI raster + markets/roads)
  Eng->>Eng: RiskModelService.predict()<br/>XGBoost + SHAP top-N
  Eng-->>API: {probability, score, band, contributions[], model_version}
  API->>DB: INSERT assessments(engine_response JSONB, status=COMPLETED)
  API->>DB: INSERT audit_events(ASSESSMENT_CREATED)
  API-->>Web: 201 AssessmentResponse
  Web->>API: POST /api/v1/narrative/brief (assessmentId)
  API->>Eng: POST /api/v1/narrative/brief
  Eng->>OAI: chat.completions (gated by OPENAI_API_KEY)
  OAI-->>Eng: brief text
  Eng-->>API: NarrativeResponse
  API-->>Web: NarrativeResponse
  Web-->>Officer: Risk band + SHAP drivers + narrative
```

## ERD — business schema

```mermaid
erDiagram
  PARCELS ||--o{ LOAN_APPLICATIONS : "parcel_ref"
  PARCELS ||--o{ ASSESSMENTS : "parcel_ref"
  LOAN_APPLICATIONS ||--o{ ASSESSMENTS : "loan_application_ref"
  ASSESSMENTS ||--|| OFFICER_DECISIONS : "one-per-assessment"
  LOAN_APPLICATIONS ||--|| OFFICER_DECISIONS : "one-per-application"

  PARCELS {
    bigint id PK
    varchar parcel_id UK
    geometry boundary "MultiPolygon, 4326"
    geometry centroid "Point, 4326"
    numeric geodesic_area_ha
    varchar state_name
    varchar district_name
    varchar soil_type "ALLUVIAL|BLACK_COTTON|RED_LATERITE|ARID_SANDY"
    timestamptz created_at
  }
  LOAN_APPLICATIONS {
    bigint id PK
    uuid application_id UK
    bigint parcel_ref FK
    numeric loan_amount_inr
    numeric scale_of_finance_inr_ha
    varchar financed_season "KHARIF_YYYY | RABI_YYYY_YY"
    varchar status "ASSESSED|ASSESSMENT_INCOMPLETE|ASSESSMENT_FAILED|DECISION_RECORDED"
  }
  ASSESSMENTS {
    bigint id PK
    uuid assessment_id UK
    bigint parcel_ref FK
    bigint loan_application_ref FK
    varchar status "COMPLETED|PARTIALLY_AVAILABLE|FAILED"
    numeric risk_probability
    smallint risk_score "0..100"
    varchar risk_band "Low|Medium|High"
    varchar model_version
    jsonb engine_response
    varchar idempotency_key UK
    char request_fingerprint
  }
  OFFICER_DECISIONS {
    bigint id PK
    uuid decision_id UK
    bigint assessment_ref FK
    bigint loan_application_ref FK
    varchar decision "APPROVE|REJECT|REFER_FOR_REVIEW|REQUEST_MORE_INFORMATION"
    boolean is_override
    varchar override_reason
    varchar comments
    varchar officer_id
  }
  AUDIT_EVENTS {
    bigint id PK
    uuid event_id UK
    varchar event_type
    varchar entity_type
    varchar entity_id
    varchar actor_id
    boolean actor_verified
    jsonb details
    timestamptz occurred_at
  }
```

## API summary (core endpoints)

| Method | Route | Request body | Response | Role rule |
|---|---|---|---|---|
| POST | `/api/v1/parcels` | `RegisterParcelRequest` (GeoJSON boundary + metadata) | `201 ParcelResponse` | `REGISTER_PARCEL` |
| GET | `/api/v1/parcels/{parcelId}` | — | `ParcelResponse` | `VIEW_PARCEL` |
| PUT | `/api/v1/parcels/{parcelId}` | `RegisterParcelRequest` | `ParcelResponse` | `REGISTER_PARCEL` |
| POST | `/api/v1/assessments` | `CreateAssessmentRequest` + `Idempotency-Key` header | `201 AssessmentResponse` | `CREATE_ASSESSMENT` |
| GET | `/api/v1/assessments/{id}` | — | `AssessmentResponse` | `VIEW_ASSESSMENT` |
| GET | `/api/v1/assessments` | query: `status,risk_band,parcel_id,page,size` | `PageResponse<AssessmentSummary>` | `LIST_ASSESSMENTS` |
| POST | `/api/v1/assessments/{id}/decision` | `RecordDecisionRequest` | `201 DecisionResponse` | `RECORD_DECISION` |
| GET | `/api/v1/decisions` | query filters | `PageResponse<DecisionResponse>` | `REVIEW_DECISIONS` |
| GET | `/api/v1/audit-events` | query filters | `PageResponse<AuditEventResponse>` | `VIEW_AUDIT` (ADMIN) |
| GET | `/api/v1/model-info` | — | `ModelInfo` | `VIEW_MODEL_INFO` |
| GET | `/api/v1/me` | — | `CurrentUserResponse` | `VIEW_SELF` |
| POST | `/api/v1/narrative/{brief\|draft-comment\|override-coach\|farmer-letter\|report}` | `NarrativeRequests.*` | `NarrativeResponse` | `USE_NARRATIVE` / `DRAFT_DECISION_NARRATIVE` |

Engine endpoints (internal, called by Core API):
`/api/v1/assessment/farm`, `/assessment/farm/batch`, `/assessment/{id}`, `/risk/predict`, `/risk/predict/batch`, `/model/info`, `/indicators/calculate`, `/indicators/{parcel_id}`, `/indicators/geometry/validate`, `/narrative/{brief|draft-comment|override-coach|farmer-letter|report}`, and `/health` on each router.
