# 06 · Known limitations (after Phase 9)

## Model and data (unchanged on purpose)

* **Model AUC — target met.** Headline is the 10-split district-held-out mean test ROC-AUC = **0.800** (σ 0.037). Fixed-seed split is 0.751. Validation 0.823. All above the 0.75 target. The model, the
  split and the training data were not changed to improve the figure.
* **All data is synthetic.** No real Sentinel-2, weather or borrower data has been processed. The UI and API label
  everything synthetic, and real sources are never silently replaced by synthetic values.
* **Only season `RABI_2023_24` can be scored.** Other seasons are refused with 422 and no score.
* **Decision support only.** Kshetrapal never approves or rejects. Every decision is a human officer's, attributed
  to their Keycloak `sub`.

## Security and operations

| Limitation | Why it is still open | Next step |
|---|---|---|
| Migration account is still the container's superuser (`kshetrapal_app`) | Used only by Flyway at startup and by operators; the API's request traffic uses `kshetrapal_runtime` (H1 closed) | A dedicated non-superuser schema owner for migrations |
| Engine has no service authentication | Architectural (network trust) | Private network or mTLS between the Core API and the engine |
| No ownership or branch scoping; Admin may record decisions | Needs a business rule and a role-matrix change | Data scoping plus maker-checker for overrides |
| Rate limits are per Core API instance and in memory | One instance in this project | Gateway (Kong) limits |
| Dev-mode Keycloak, HTTP, password-grant dev client | Local demonstration only | Production checklist in `docs/06-security/08_…` |
| Audit is append-only in the DB only | No external write-once store yet | Ship events to a WORM store |
| Java dependencies not CVE-scanned | No offline scanner | OWASP dependency-check in CI |
| Web app has no CSP of its own | Served by the Vite dev server | Security headers on the production host |

## Product

* No paginated parcel list and no dashboard summary endpoint. Reviewed in Phase 9 and judged unnecessary for the
  current workflows: parcels are found by ID or through recent assessments, and dashboard totals are exact via
  `size=1` queries.
* No boundary map, no portfolio map, no drift monitoring or retraining APIs.
* Re-assessing an existing application is possible through the API but not exposed in the UI.
* The Python engine's own result store is in memory only. This has no effect on the product: the Core API calls
  it with `store_result=false` and keeps the complete result in PostgreSQL. A durable engine store would only
  matter if clients called the engine directly, which the architecture forbids.

## Verification gaps (stated honestly)

* Live **UI** walkthroughs in Phase 9: Loan Officer only (from Phase 8). Credit Manager, Risk Analyst and Admin
  were verified live at the API level and by automated UI tests, not by a live browser session.
* Performance figures come from one workstation with a small database. They are not a load test.
* The DB-outage response after the timeout fix was re-measured on `/actuator/health`, not on an authenticated
  API call.
