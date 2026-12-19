# 08 · Testing

`npm test` runs Vitest in jsdom. The API is mocked with **MSW** at the network layer, so tests exercise the real
`ApiClient` (headers, problem+json parsing, refresh, timeouts). Keycloak is replaced by `FakeAuthClient`
(`src/test/utils.tsx`). Fixtures in `src/test/fixtures/` are **synthetic**: a real stored COMPLETED assessment of
`SYN-PB-LDH-000001`, the engine's partial (`INSUFFICIENT_INDICATOR_DATA`) and failed (`INVALID_GEOMETRY`) fixtures
from the Java test suite, and the model-info response.

## Suites (90 tests, 8 files)

| File | Covers |
|---|---|
| `src/lib/lib.test.ts` (24) | WKT checks (closure, ranges, swapped axes warned not fixed), override rule table, engine reader (SHAP sign split, nulls for partial, no zeros), role map per role, loan-term / parcel / decision validation |
| `src/api/client.test.ts` (9) | bearer token, filters, problem+json → `ApiError`, 401 refresh-and-retry, session expiry, 403 without logout, timeout, network error, Idempotency-Key + 201/200, path encoding |
| `src/auth/auth.test.tsx` (7) | signing-in screen, identity-service-down screen, session lost → expired screen, 401 after failed refresh, sign-out, **no tokens in localStorage/sessionStorage/cookies**, roles from `/me` |
| `src/pages/__tests__/access.test.tsx` (24) | sidebar per role, no-role user, **13 typed-in URLs across roles show "not available" and call no protected API**, permitted roles open screens, backend 403 surfaced, 404 route |
| `src/pages/__tests__/dashboard.test.tsx` (3) | API totals, band distribution, recent list, role quick actions, empty state, tablet drawer |
| `src/pages/__tests__/assessment.test.tsx` (9) | 5-step wizard with exact request body and key, partial result shows no score, engine outage + retry with same key, unregistered parcel, 8 detail sections, SHAP direction, null-risk enforcement, failed result, no model-info call for officers, not found |
| `src/pages/__tests__/decision.test.tsx` (7) | validation, confirmation, body without `officerId`, override reason for REJECT-on-Low, APPROVE-on-partial override, 409 duplicate keeps form, 403, existing decision read-only, failed not decidable |
| `src/pages/__tests__/screens.test.tsx` (7) | parcel validation and unchanged boundary, API geometry error, audit legacy rows and read-only, filter → query params, pagination, analyst compare, model metrics, model-info outage |

## Results (2026-12-17)

| Check | Result |
|---|---|
| `npm test` | **90 passed** (8 files) |
| `npm run typecheck` | 0 errors |
| `npm run build` | success: 34.6 kB CSS, 509 kB JS (154 kB gzip) |
| Java (`mvn -o clean test`, core-api) | **200 passed** (run on a repo-shaped copy so the running :8080 app was not touched) |
| Python (`pytest -q -W error::DeprecationWarning -W error::FutureWarning`) | **296 passed** |

## Responsive checks

The layout uses Tailwind breakpoints: sidebar fixed at ≥ 1024 px and a drawer below (tested), grids collapse to one
column below 768 px, and tables scroll horizontally. A live visual check at desktop (1280 px) and tablet (768 px)
widths is part of the live verification with real sign-in.

## Live verification (2026-12-17, signed in as `dev-officer`)

The tester signed in to Keycloak (`localhost:8180`, realm `kshetrapal`) in the browser themselves. The agent did not see the password. All
data is synthetic: parcel `SYN-PB-LDH-000003` and its boundary come from the Phase 2 synthetic dataset.

| # | Check | Result | Evidence |
|---|---|---|---|
| 1 | Keycloak redirects back to the frontend | Pass: lands on `http://localhost:5173/`, header shows dev-officer · Loan officer | `01_dashboard_loan_officer.jpg` |
| 2 | Loan Officer dashboard and navigation | Pass: sidebar shows exactly Dashboard, Register parcel, New assessment, Assessment history, Record decisions; dashboard totals come from the API | `01` |
| 3 | Register a synthetic parcel | Pass: `POST /parcels` returns 201; computed geodesic area 6.1226 ha vs declared 6.142 ha; boundary stored unchanged as MULTIPOLYGON | `02_register_parcel_form.jpg`, `03_parcel_registered.jpg` |
| 4 | Create a synthetic assessment | Pass: 5-step wizard (₹3,00,000, wheat, ratio 0.8, RABI_2023_24) → assessment `6617f743…`, status COMPLETED | `04_assessment_review.jpg`, `05_assessment_result.jpg` |
| 5 | Probability, band, SHAP reason codes, indicators, provenance | Pass: 18.9 %, Medium (score 19), model `3.0.0-xgboost-f101f302`; 5 increasing and 5 protective SHAP factors, each matching its reason code's direction (CRP01, TMP02, CRP02, VEG06, SOI01 / MKT04, MKT01, LON01, IRR02); 6 indicator groups; provenance shows `kshetrapal_phase2_synthetic:pilot`, Sufficient coverage, nothing imputed | `05`, `06_shap_reason_codes.jpg`, `09_details_indicators.jpg`, `10_details_provenance.jpg` |
| 6 | History and details | Pass: new row at the top of history (Completed, Medium, 18.9 %, Pending); details page shows all 8 sections | `07_assessment_history.jpg`, `08_details_overview.jpg` |
| 7 | Record an officer decision | Pass: empty submit is blocked ("Comments are required."); REFER_FOR_REVIEW with a comment → confirmation step → `POST …/decision` 201 | `11_decision_confirm.jpg`, `12_decision_recorded.jpg` |
| 8 | Decision persisted and retrievable | Pass: after a full page reload the details page shows the decision (dev-officer, Loan officer, verified identity, Keycloak subject). The database row in `officer_decisions` has `officer_verified = t`, `is_override = f`, and `audit_events` holds PARCEL_REGISTERED, ASSESSMENT_CREATED and OFFICER_DECISION_RECORDED for the same actor | `12` |
| 9 | Role-restricted URLs | Pass: typing `/audit`, `/model` or `/decisions` shows "This screen is not available for your role". The network log for those navigations shows only `GET /api/v1/me` (plus CORS preflight); no `/audit-events`, `/model-info` or decision-list calls | `13_restricted_url_audit.jpg` |

Storage check during the session: no cookies and no sessionStorage. localStorage held only keycloak-js's short-lived
`kc-callback-*` login-state entries (nonce, PKCE verifier, redirect URI), with no access, refresh or ID tokens.

Screenshots were captured at a 1366×900 viewport, scaled to 800 px wide. They contain no passwords, tokens, URL fragments or
personal data; the identifiers shown are synthetic records and the dev user's Keycloak subject.
