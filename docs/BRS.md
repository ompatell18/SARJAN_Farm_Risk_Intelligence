# BRS — Kshetrapal Farm Risk Intelligence

**Hackathon:** Amnex Internal Innovation Hackathon — Kshetrapal · **Team:** Mini Logic

## Problem

Agricultural lenders lack **objective, explainable farm-risk data** at the moment a loan is being decided. Loan officers fall back on subjective field visits and paper records, so two officers can score the same parcel differently and auditors cannot reconstruct why a loan was approved or rejected.

> Default/NPA rates in Indian agri-lending and officer time-per-case: **[TO CONFIRM]** (metric + source pending).

## Target users (personas)

| Persona | Primary job on the platform |
|---|---|
| **Loan officer** (field) | Register a farm parcel, launch an assessment, record the decision |
| **Credit manager** | Review officer decisions and overrides, inspect model behaviour |
| **Risk analyst** | Drill into indicators and SHAP contributions, read model metrics |
| **Bank admin** | User/role setup (via Keycloak) and the append-only audit trail |

## Value proposition — better than the status quo

- **Decision in seconds, not days.** Officer draws a polygon (or uploads boundary) → engine returns risk band, probability, top SHAP drivers and a plain-language narrative.
- **Explainable, not black-box.** Every assessment carries the model version, feature contributions and the exact engine response, stored verbatim in `assessments.engine_response`.
- **Auditable by construction.** `audit_events` is DB-level append-only (trigger blocks UPDATE/DELETE/TRUNCATE); every parcel registration, assessment, engine failure and officer decision lands there with a verified actor id.
- **Roles enforced twice.** Keycloak JWT roles gate the UI (`SCREEN_ACCESS`) and are re-checked per endpoint with `@PreAuthorize` (`Roles.java`).
- **No lender lock-in to a model.** Risk model artifacts are versioned on disk (`services/ai-geo-engine/models/<version>/`) with metrics and feature columns — swap in a new model without touching the API.

## What makes it a "wow"

End-to-end **explainable farm-risk score**: parcel polygon → NDVI + market/road geospatial indicators → calibrated XGBoost probability → top-N SHAP drivers → LLM-written officer brief and farmer letter, all stored and audit-linked to the officer who acted on it.
