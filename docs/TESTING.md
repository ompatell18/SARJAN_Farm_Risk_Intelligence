# Testing — Kshetrapal Farm Risk Intelligence

Traceability: every FR in [FRS.md](./FRS.md) has at least one happy-path and one failure-path row. Status is honest: `⬜ Not run` means the author did not execute the test in this writing session.

| Req ID | Feature | Endpoint / module | Test input | Expected output | Status |
|---|---|---|---|---|---|
| FR-01-H | Register valid parcel | `POST /api/v1/parcels` (`ParcelController`) | valid MultiPolygon in EPSG:4326, area 1.2 ha, `soil_type=ALLUVIAL` | `201` with `geodesic_area_ha ≈ 1.2`, centroid, audit `PARCEL_REGISTERED` | ⬜ Not run — `curl` example in README |
| FR-01-F1 | Reject invalid geometry | `POST /api/v1/parcels` | self-intersecting polygon | `400` problem-detail; no row written (`ck_parcels_boundary_valid`) | ⬜ Not run |
| FR-01-F2 | Reject out-of-range area | `POST /api/v1/parcels` | area 500 ha | `400` (`kshetrapal.geometry.max-area-ha: 100`) | ⬜ Not run |
| FR-01-F3 | Reject duplicate `parcel_id` | `POST /api/v1/parcels` ×2 | same `parcel_id` | 2nd request `409`; `uq_parcels_parcel_id` | ⬜ Not run |
| FR-02-H | Create assessment | `POST /api/v1/assessments` | existing parcel, loan 150 000 INR, Kharif, `Idempotency-Key: k1` | `201` with `status=COMPLETED`, `risk_band∈{Low,Medium,High}`, `model_version` set | ⬜ Not run |
| FR-02-F1 | Engine timeout | same | engine down | `AssessmentResponse` with `status=FAILED` + `error_code`; audit `ASSESSMENT_ENGINE_FAILURE` | ⬜ Not run |
| FR-02-F2 | Idempotency replay | `POST /api/v1/assessments` with `k1` twice, same body | 2nd call returns 1st result; no 2nd row (`uq_assessments_idempotency_key`) | ⬜ Not run |
| FR-02-F3 | Idempotency mismatch | `POST` with `k1` but changed body | `409` / problem-detail; `request_fingerprint` guard | ⬜ Not run |
| FR-03-H | Get assessment | `GET /api/v1/assessments/{id}` | valid id, role `RISK_ANALYST` | `200 AssessmentResponse` including `engine_response` | ⬜ Not run |
| FR-03-F | Role denied | same | token with no Kshetrapal role | `403` problem-detail + audit via `AccessDeniedRecorder` | ⬜ Not run |
| FR-04-H | List assessments (page) | `GET /api/v1/assessments?page=0&size=20` | seeded 25 rows | 1st page 20, 2nd page 5; `size=500` → clamp to 100 | ⬜ Not run |
| FR-05-H | Record decision | `POST /api/v1/assessments/{id}/decision` | `APPROVE` with comments, `is_override=false` | `201 DecisionResponse`; audit `OFFICER_DECISION_RECORDED`; loan → `DECISION_RECORDED` | ⬜ Not run |
| FR-05-F1 | Override without reason | same | `is_override=true`, `override_reason=""` | `400` (`ck_officer_decisions_override`) | ⬜ Not run |
| FR-05-F2 | Second decision on same assessment | call `/decision` twice | 2nd call `409` (`uq_officer_decisions_assessment`) | ⬜ Not run |
| FR-06-H | Review decisions | `GET /api/v1/decisions` | `CREDIT_MANAGER` role | `200 PageResponse<DecisionResponse>` | ⬜ Not run |
| FR-07-H | Model info | `GET /api/v1/model-info` | engine up | version, feature columns, metrics | ⬜ Not run |
| FR-07-F | Engine down | same | engine stopped | `503` problem-detail | ⬜ Not run |
| FR-08-H | Narrative brief | `POST /api/v1/narrative/brief` | assessment id, `OPENAI_API_KEY` set | `NarrativeResponse` text | ⬜ Not run |
| FR-08-F | Narrative disabled | same | `OPENAI_API_KEY` unset | `/narrative/health` → `enabled=false`; brief call rejected / disabled | ⬜ Not run |
| FR-09-H | Audit list (admin) | `GET /api/v1/audit-events` | ADMIN role | `200 PageResponse<AuditEventResponse>` | ⬜ Not run |
| FR-09-F1 | Audit list (non-admin) | same | `LOAN_OFFICER` role | `403` | ⬜ Not run |
| FR-09-F2 | Mutate audit event | SQL `UPDATE audit_events ...` | — | Postgres raises `audit_events is append-only` (trigger) | ⬜ Not run |
| FR-10-H | Current user | `GET /api/v1/me` | any valid JWT | `{userId, roles[], tokenVerified:true}` | ⬜ Not run |
| FR-11-H | Indicator calculate | `POST /api/v1/indicators/calculate` | parcel GeoJSON, Kharif | `IndicatorResponse` with `uses_synthetic_data` flag | ⬜ Not run |
| FR-11-F | NDVI coverage below threshold | same, low-coverage polygon | provider marked unavailable; synthetic fallback kicks in | ⬜ Not run |
| FR-12-H | Risk predict | `POST /api/v1/risk/predict` (internal) | indicator vector | `{probability, score, band, contributions[]}` | ⬜ Not run |
| FR-12-F | Model not loaded | same | `models/LATEST` missing | `/risk/health` reports not ready; endpoint `503` | ⬜ Not run |

## How to run these (manual, hackathon)

```powershell
# 1. bring the stack up (PORT is required by the prod compose profile)
$env:PORT="8080"; $env:POSTGRES_PASSWORD="dev-only"; $env:KSHETRAPAL_DB_PASSWORD="dev-only"; $env:KEYCLOAK_DB_PASSWORD="dev-only"; $env:KEYCLOAK_ADMIN_PASSWORD="dev-only"
docker compose -f docker-compose.prod.yml --profile prod up --build
```

```powershell
# 2. engine unit + integration tests
cd services/ai-geo-engine; pytest -q
```

```powershell
# 3. core API tests
cd services/core-api; ./mvnw -q test
```

```powershell
# 4. web tests
cd frontend; npm ci; npm test
```

Each row above lists the smallest `curl` / UI action needed; flip `⬜ Not run` → `✅ Pass` or `❌ Fail` after running.
