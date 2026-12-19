# 04 · Role-based navigation

Roles come exclusively from `GET /api/v1/me` (`roles` derived by the backend from `realm_access.roles`). The
mapping in `src/lib/access.ts` is a **user-experience mirror** of the backend matrix; the backend enforces it again.

## Sidebar per role

| Role | Items |
|---|---|
| LOAN_OFFICER | Dashboard · Register parcel · New assessment · Assessment history · Record decisions |
| CREDIT_MANAGER | Dashboard · Assessment history · Decision review · Model information |
| RISK_ANALYST | Dashboard · Assessment history · Indicators & explanations · Model information |
| ADMIN | Dashboard · Parcel management · Assessment history · Model information · Audit events |
| (no Kshetrapal role) | nothing; every screen shows "not available for your role" |

Assessment details are reached from history or dashboard links (all roles). The decision screen is reached from an
assessment (LOAN_OFFICER, ADMIN).

## Routes and allowed roles

| Route | Screen | Roles (UX guard) | Backend endpoint(s) |
|---|---|---|---|
| `/` | Dashboard | all | `GET /assessments`, `/decisions` (CM, ADMIN), `/audit-events` (ADMIN) |
| `/parcels/new` | Register parcel | LO, ADMIN | `POST /parcels` |
| `/parcels` | Parcel management | ADMIN | `GET /parcels/{id}` |
| `/parcels/:id` | Parcel record | all | `GET /parcels/{id}`, `GET /assessments?parcelId=` |
| `/assessments/new` | 5-step assessment | LO, ADMIN | `GET /parcels/{id}`, `POST /assessments` |
| `/assessments` | History with filters | all | `GET /assessments` |
| `/assessments/:id` | Details (8 sections) | all | `GET /assessments/{id}`, `GET /model-info` (only if permitted) |
| `/assessments/:id/decision` | Record decision | LO, ADMIN | `POST /assessments/{id}/decision` |
| `/decisions/pending` | Awaiting decision | LO, ADMIN | `GET /assessments` |
| `/decisions` | Decision review | CM, ADMIN | `GET /decisions` |
| `/analysis` | Indicators, SHAP, compare | RA, ADMIN | `GET /assessments`, `GET /assessments/{id}` |
| `/model` | Model information | RA, CM, ADMIN | `GET /model-info` |
| `/audit` | Audit events | ADMIN | `GET /audit-events` |

## Typed-in URLs

`RequireScreen` wraps every route. Opening a screen the role cannot use shows *"This screen is not available for
your role"* and the page's protected API calls are **never issued** (tests assert that only `/api/v1/me` is
called). If the guard were bypassed (for example by editing the bundle), the Core API still answers 403 and the UI
shows "Not permitted".
