# 09 · API integration summary

## Browser → Core API (`http://127.0.0.1:8080`, Bearer access token from Keycloak `kshetrapal-web`)

| Method | Path | Roles | Success | Main errors | Used by screen |
|---|---|---|---|---|---|
| GET | `/api/v1/me` | any valid token | 200 `{subject, username, roles[], tokenExpiresAt}` | 401 | Shell, navigation |
| POST | `/api/v1/parcels` | Officer, Admin | 201 parcel (+ `Location`) | 400 validation, 409 duplicate, 422 `INVALID_GEOMETRY` | Register parcel |
| GET | `/api/v1/parcels/{parcelId}` | all four | 200 | 404 `PARCEL_NOT_FOUND` | Parcel lookup and details |
| POST | `/api/v1/assessments` (`Idempotency-Key` optional) | Officer, Admin | 201 new / 200 replay | 404 parcel, 409 key reused or decision recorded, 422 `ENGINE_REJECTED_REQUEST`, 502/503/504 engine | New assessment wizard |
| GET | `/api/v1/assessments/{id}` | all four | 200 full result (`risk` only if COMPLETED, engine JSON in `result`, `officerDecision`) | 404 | Assessment details, analysis |
| GET | `/api/v1/assessments` | all four | 200 page; filters `parcelId`, `status` (one or several), `hasDecision` *(Phase 9)*, `riskBand`, `modelVersion`, `applicationId`, `from`, `to`, `page`, `size ≤ 100` | 400 | History, dashboard totals, decision queue |
| POST | `/api/v1/assessments/{id}/decision` | Officer, Admin | 201 decision (officer = token `sub`) | 403 `OFFICER_IDENTITY_MISMATCH`, 409 already decided or FAILED, 422 `OVERRIDE_REASON_REQUIRED` | Record decision |
| GET | `/api/v1/decisions` | Manager, Admin | 200 page; filters `officerId`, `decision`, `override`, `from`, `to` | 400 | Decision review, dashboard |
| GET | `/api/v1/model-info` | Analyst, Manager, Admin | 200 (engine model info, relative paths) | 502/503/504 | Model information |
| GET | `/api/v1/audit-events` | Admin | 200 page; filters `eventType`, `actorId`, `entityType`, `entityId`, `outcome`, `from`, `to` | 400 | Audit viewer, dashboard |
| GET | `/actuator/health` | public | 200 `UP` / 503 `DOWN` (no details) | — | Operations |

**Behaviour common to all endpoints:**
* Errors are `application/problem+json` with a stable `code` and `requestId`; the `X-Request-Id` response header
  carries the same ID.
* 401 without a valid token; 403 `ACCESS_DENIED` (audited) for the wrong role.
* **429 `RATE_LIMITED` + `Retry-After`** above the per-user limits *(Phase 9)*.
* CORS allows the configured origin only, without credentials. Exposed headers: `Location`, `X-Request-Id`,
  `WWW-Authenticate`, `Retry-After`.

## Core API → Engine (`http://127.0.0.1:8000`, server to server only)

| Core API use | Engine endpoint | Contract |
|---|---|---|
| Create assessment | `POST /api/v1/assessment/farm` | Request: `parcel_id`, `boundary_wkt` (from PostGIS), `crs_epsg=4326`, `declared_area_ha`, `soil_type`, `loan_terms{loan_amount_inr, loan_to_sof_ratio \| scale_of_finance_inr_ha, financed_crop, financed_season}`, `store_result=false`. Response: `status` (completed / partially_available / failed), `risk_prediction` (only when completed), `explainability` (SHAP values, base log-odds, contributors, reason codes, consistency), `agricultural_indicators`, `data_provenance`, `model_input_validation`, `disclaimers`. |
| Model information | `GET /api/v1/model/info` | Version, features, metrics (test ROC-AUC 0.7032), risk bands, synthetic warning; paths service-relative *(Phase 9)* |

**Error mapping in the Core API (`AssessmentService.toApiException`):**

| Engine outcome | Core API response |
|---|---|
| Connection refused | 503 `ENGINE_UNAVAILABLE` |
| Read timeout | 504 `ENGINE_TIMEOUT` |
| 5xx | 502 `ENGINE_ERROR` |
| Unparseable or oversize response | 502 `ENGINE_INVALID_RESPONSE` |
| 422 request validation | 422 `ENGINE_REJECTED_REQUEST` (field names only) |

An engine-reported `failed` assessment, for example invalid geometry, is **stored** as `FAILED` and returned with
201. The parser rejects any response that carries a risk without status `completed`.

## Core API → PostgreSQL/PostGIS

* **Flyway V1 (schema) and V2 (authenticated identity):** run with the owner account, or with
  `KSHETRAPAL_DB_MIGRATION_*` when it is set *(Phase 9)*.
* **Runtime access:** JPA plus one bound-parameter PostGIS query: `ST_IsValid`, geodesic `ST_Area`, `ST_Centroid`.
* **`audit_events`:** INSERT and SELECT only; UPDATE, DELETE and TRUNCATE are blocked by triggers.

## Contracts verified live in Phase 9

Every row in the first table was exercised with real tokens: 116 checks, see [02](02_integration_test_report.md).
The engine contract was exercised through the Core API and directly (server side, for timing).
