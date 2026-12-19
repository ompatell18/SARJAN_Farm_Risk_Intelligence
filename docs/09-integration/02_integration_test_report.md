# 02 · Integration test report

## Flow under test

```
Browser (React, keycloak-js PKCE) ──Bearer JWT──▶ Core API :8080 (Spring Boot, resource server)
                                                     │  REST, store_result=false, timeouts 2 s / 30 s
                                                     ▼
                                                  Engine :8000 (FastAPI, XGBoost + SHAP)   [loopback only]
                                                     │
Core API ──JDBC (Flyway, JPA, PostGIS functions)──▶ PostgreSQL 18 + PostGIS (Docker, 127.0.0.1:55432)
```

The browser never calls the engine:
* The production bundle contains only the Core API (`127.0.0.1:8080`) and Keycloak (`localhost:8180`) origins,
  and no engine path such as `/api/v1/assessment/farm`, `/model/info` or `/indicators`.
* The engine sends no CORS headers, so a browser could not read its responses even if it tried.

## Live run

**Script:** `tools/phase9/live_verify.py --outage`, run on 2026-12-17 from 12:34 UTC on the developer
workstation.

**Tokens:** issued by Keycloak for `dev-officer`, `dev-manager`, `dev-analyst` and `dev-admin`. The operator
typed the passwords with hidden input; they were never stored or printed.

**Data:** synthetic parcels `SYN-PB-LDH-000011` and `SYN-PB-LDH-000012` from the Phase 2 pilot, plus
`SYN-P9-NODATA-37a6d482`, a synthetic parcel with no indicator data.

**Result:** 116/116 checks passed. Evidence: `evidence/live_verification_20261217T123441Z.json`.

| Area | Checks performed (live) | Result |
|---|---|---|
| Authentication and JWT propagation | Requests without a token, with a forged token, or with an `X-User-Id` header get 401. `/me` returns the token's own `sub` and exactly one role per user. | Pass |
| Parcel registration and geometry | Synthetic parcel → 201 (geodesic area computed by PostGIS). Duplicate → 409. Self-intersecting bow-tie → 422 `INVALID_GEOMETRY`, not stored. SQL-injection-shaped ID → 400. | Pass |
| Indicators, risk prediction and SHAP | Assessment → 201 `COMPLETED` in 240 ms. Checks on the result: <ul><li>the score is `round(100·p)` and the band matches the 0.15 / 0.30 thresholds;</li><li>**SHAP additivity recomputed independently**: \|base + ΣSHAP − logit(p)\| = 0.000016;</li><li>the top contributors equal the SHAP values, with the right signs;</li><li>all 9 reason codes match their feature's SHAP value and direction.</li></ul> | Pass |
| Provenance and data honesty | All 6 indicator groups carry a source; every synthetic-provider value is labelled `synthetic`; no group claims `real_declared` data; `usesSyntheticData=true`; the decision-support flag and disclaimers are present. | Pass |
| Model transparency | The assessment's model version equals the active model, `3.0.0-xgboost-f101f302`. Test ROC-AUC is reported as 0.7032. The synthetic warning is present, and there are no host paths. | Pass |
| Partial and failed handling | An unsupported season gives 422 `ENGINE_REJECTED_REQUEST` with no score. A parcel without indicator data is stored as `PARTIALLY_AVAILABLE` / `INSUFFICIENT_INDICATOR_DATA` with no score and no synthetic substitute. | Pass |
| Officer decisions | Someone else's `officerId` → 403 `OFFICER_IDENTITY_MISMATCH` (audited). Approving without a score without a reason → 422. An override with a reason → 201 `override=true`. A normal decision is recorded as the token subject, `officerVerified=true`. Second decision → 409. Re-assessing a decided application → 409. | Pass |
| History and details | The detail view shows the decision. The `hasDecision=true` / `false` filters split decided and awaiting assessments. | Pass |
| Duplicate requests and retries | Idempotent replay → 200 with the same ID. Same key with a different body → 409. **8 concurrent requests with the same key create exactly one assessment** (one 201, seven 200, one database row). 8 concurrent distinct requests → 8 × 201. | Pass |
| Audit persistence | The officer's actions are audited under the officer's `sub` with `LOAN_OFFICER`. Every 403 from every role is audited with the right actor and request ID (16/16). No audit row contains WKT or a JWT. | Pass |
| Engine unavailable | Engine process killed: assessment → 503 `ENGINE_UNAVAILABLE` in 63 ms, nothing stored, no host, port or exception text in the body, an `ASSESSMENT_ENGINE_FAILURE` audit row written. Stored assessments stay readable. After a restart (ready in 4.6 s) the next assessment → 201. | Pass |
| PostgreSQL unavailable | Container stopped: API → 5xx problem with no SQL or JDBC details, and health → 503. After `docker start` the API recovered by itself (5.3 s), with data intact. | Pass (finding F4 fixed afterwards; see the performance report) |
| Persistence across restarts | Assessments from Phase 8 are still listed after the Core API was restarted twice in this phase. | Pass |

## Automated integration coverage (added in Phase 9)

| Test | What it proves |
|---|---|
| `AssessmentApiIT.listFiltersByDecisionStatusAndSeveralStatuses` | `hasDecision` and multi-status filters, exact totals across pages, 400 on bad values |
| `AssessmentApiIT.logsContainNoLoanAmountsCoordinatesOrParcelIds` (rewritten) | No coordinates, amount, WKT, parcel ID, DB password or JWT in logs, without timestamp false positives |
| `RateLimitIT` | The limiter is wired into the real security chain: 429 with `Retry-After`, no audit write, 401 unaffected |
| `UserRateLimitFilterTest` (4) | Per-user and per-window counting, reads vs writes, unauthenticated requests not counted, switch-off |
| `LeastPrivilegeRoleIT` | The runtime role can use the API tables but cannot delete, truncate, disable triggers, set `session_replication_role`, drop tables or create tables |
| `test_model_info_and_health_expose_no_absolute_host_paths`, `TestPublicPath` | No host paths in engine responses |
| `decision.test.tsx` › decisions awaiting the officer | The queue asks for `hasDecision=false` and `status=COMPLETED,PARTIALLY_AVAILABLE` and shows the exact total |

Not changed (already covered since Phases 6 and 7): engine timeout, 5xx and invalid-response mapping
(`AssessmentEngineClientTest`); the 10 × 4 role matrix with signed tokens (`AuthorizationMatrixTest`); real
Keycloak tokens (`KeycloakIT`); token validation (`TokenValidationTest`).

## Final regression (Part 10)

| Suite | Command | Result |
|---|---|---|
| Java (unit, slice, Testcontainers, Keycloak container) | `mvn test` (JDK 25), on a copy laid out like the repository | **210 / 210 passed**, BUILD SUCCESS (since H1 closure, every integration test runs the app as `kshetrapal_runtime`) |
| Python | `.venv\Scripts\pytest` | **298 / 298 passed** |
| Frontend tests | `npm test` | **91 / 91 passed** (8 files) |
| TypeScript | `npm run typecheck` | clean |
| Production build | `npm run build` | success; initial JS 432.7 kB (134.8 kB gzip) + 26 route chunks |
| Live system | `tools/phase9/live_verify.py --outage` | **116 / 116** |
| Service startup | PostGIS and Keycloak (`docker compose`, healthy), engine (`uvicorn`), Core API (`run-local.ps1`), Vite | all healthy; health endpoints 200 |

The Java run first showed 4 `KeycloakIT` errors. These came only from running a scratch copy that lacked
`../../infra/keycloak/import`. With the repository layout mirrored, all passed.
