# 04 · Authorization matrix

Enforced in the Java backend in two layers: URL rules in `SecurityConfig`, which run before request-body
validation (so a role that may not call an endpoint gets 403, never a 400 that reveals validation rules), and
`@PreAuthorize` on every controller method (rules in `security/Roles.java`). `AuthorizationMatrixTest` checks every cell below (10 endpoints × 4 roles, with real
signed tokens) and also checks that no endpoint except `/me` is reachable without a token or without a Kshetrapal
role.

✅ allowed · ⛔ 403 `ACCESS_DENIED` (audited) · every `/api/v1/**` endpoint returns 401 without a valid token.

| Endpoint | LOAN_OFFICER | CREDIT_MANAGER | RISK_ANALYST | ADMIN | Notes |
|---|:-:|:-:|:-:|:-:|---|
| `GET /actuator/health` | public | public | public | public | Only `{"status":"UP"}` plus probe group names, no details |
| `POST /api/v1/parcels` | ✅ | ⛔ | ⛔ | ✅ | Register a parcel |
| `GET /api/v1/parcels/{parcelId}` | ✅ | ✅ | ✅ | ✅ | |
| `POST /api/v1/assessments` | ✅ | ⛔ | ⛔ | ✅ | Calls the Python engine |
| `GET /api/v1/assessments/{id}` | ✅ | ✅ | ✅ | ✅ | Full result, indicators, explanations |
| `GET /api/v1/assessments` | ✅ | ✅ | ✅ | ✅ | Portfolio listing / filters |
| `POST /api/v1/assessments/{id}/decision` | ✅ | ⛔ | ⛔ | ✅ | Officer = token `sub`; business rules unchanged |
| `GET /api/v1/decisions` *(new)* | ⛔ | ✅ | ⛔ | ✅ | Review officers' decisions (filters: officerId, decision, override, from/to) |
| `GET /api/v1/model-info` *(new)* | ⛔ | ✅ | ✅ | ✅ | Passes through the engine's `GET /api/v1/model/info` unchanged |
| `GET /api/v1/audit-events` *(new)* | ⛔ | ⛔ | ⛔ | ✅ | Read-only audit trail |
| `GET /api/v1/me` *(new)* | ✅ | ✅ | ✅ | ✅ | Any valid token, even without a Kshetrapal role |
| any other path | ⛔ | ⛔ | ⛔ | ⛔ | `denyAll` (401 without token, 403 with) |
| user / role administration | | | | Keycloak console | Not part of the business API |

## Role intent

| Role | Can | Cannot |
|---|---|---|
| `LOAN_OFFICER` | Register and view parcels, run and view assessments, record decisions as themselves | Review other officers' decisions, read audit, see model internals |
| `CREDIT_MANAGER` | View assessments and portfolio, review decisions, view model info | Create parcels or assessments, record decisions, read audit |
| `RISK_ANALYST` | View assessments, indicators, explanations, portfolio and model info | Create anything, record or review decisions, read audit |
| `ADMIN` | Everything in the business API, including audit; manage users in Keycloak | — (a separate Keycloak permission set governs realm settings) |

## Decisions and business rules

`POST /assessments/{id}/decision` keeps every Phase 6 rule: one decision per assessment and application, no
decision on FAILED assessments, an override reason when the decision contradicts the band, and never an
automated decision. "Manager approval of officer decisions" is **review only** in this phase; there is no
approve-the-decision workflow (see the limitations doc).
