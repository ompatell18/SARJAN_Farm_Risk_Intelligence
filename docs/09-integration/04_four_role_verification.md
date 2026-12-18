# 04 · Four-role verification

**Legend:**
* **Live API**: real Keycloak tokens against the running Core API (`tools/phase9/live_verify.py`, 2026-12-17).
* **Live UI**: performed in the browser.
* **Automated**: unit, slice or integration tests only.

| Role (user) | Live API | Live UI | Automated |
|---|---|---|---|
| Loan Officer (`dev-officer`) | ✅ full workflow + matrix | ✅ Phase 8 (9/9, 13 screenshots) | ✅ |
| Credit Manager (`dev-manager`) | ✅ matrix + decision review | ⬜ not performed in Phase 9 | ✅ |
| Risk Analyst (`dev-analyst`) | ✅ matrix + model info | ⬜ not performed in Phase 9 | ✅ |
| Admin (`dev-admin`) | ✅ matrix + audit viewer queries | ⬜ not performed in Phase 9 | ✅ |

Live UI for the Credit Manager, Risk Analyst and Admin was **not** performed. Their screens and navigation are
verified by the frontend tests (`access.test.tsx`, `screens.test.tsx`, `dashboard.test.tsx`), and their API
permissions are verified live above. The demo guide covers walking through those screens live.

## Live API results (all passed)

Endpoint × role. Allowed POSTs were probed with an empty body: 400 proves authorization passed without creating
anything. Denied calls must be 403 `ACCESS_DENIED`, returned before validation.

| Endpoint | Officer | Manager | Analyst | Admin |
|---|---|---|---|---|
| `GET /me` (own `sub`, exactly one role) | 200 | 200 | 200 | 200 |
| `POST /parcels` | 400 (allowed) | 403 | 403 | 400 (allowed) |
| `GET /parcels/{id}` | 200 | 200 | 200 | 200 |
| `POST /assessments` | 400 (allowed) | 403 | 403 | 400 (allowed) |
| `GET /assessments` | 200 | 200 | 200 | 200 |
| `GET /assessments/{random}` | 404 | 404 | 404 | 404 |
| `POST /assessments/{id}/decision` | 400 (allowed) | 403 | 403 | 400 (allowed) |
| `GET /decisions` | 403 | 200 | 403 | 200 |
| `GET /model-info` | 403 | 200 | 200 | 200 |
| `GET /audit-events` | 403 | 403 | 403 | 200 |
| `GET /internal/anything` | 403 | 403 | 403 | 403 |
| No token (8 endpoints), forged token, `X-User-Id` header | 401 | | | |

**Role workflows (live):**
* **Officer:** register → assess → explain → decide → history, as in [02](02_integration_test_report.md).
  Manually calling the decision endpoint with another person's `officerId` → 403 and audited.
* **Credit Manager:** sees the officer's 4 decisions with verified identity; the `override=true` filter returns
  the override with its reason; can open the assessment with its explanation; cannot record decisions (403).
* **Risk Analyst:** reads model info (version, test ROC-AUC 0.7032, synthetic warning, no host paths); cannot
  read decisions or audit (403).
* **Admin:** the audit viewer queries show the officer's `PARCEL_REGISTERED`, `ASSESSMENT_CREATED`,
  `OFFICER_DECISION_RECORDED`, `ASSESSMENT_ENGINE_FAILURE` and `ACCESS_DENIED` events under the officer's `sub`
  with `LOAN_OFFICER`. **Every 403 from every role (16/16) is in the audit with the right actor and request ID.**

## Frontend navigation matches backend authorization

`frontend/src/lib/access.ts` derives screens from roles returned by `GET /me`. `access.test.tsx` checks that every
restricted URL shows "not available for your role" and calls nothing that would be denied. The backend
enforces the same rules independently, as the live matrix shows.

| Screen | Officer | Manager | Analyst | Admin |
|---|---|---|---|---|
| Register parcel / New assessment / Record decisions | ✅ | — | — | ✅ (record decisions is officer-only in navigation) |
| Decision review | — | ✅ | — | ✅ |
| Model information | — | ✅ | ✅ | ✅ |
| Audit events | — | — | — | ✅ |
| Dashboard, history, assessment and parcel details | ✅ | ✅ | ✅ | ✅ |
