# 01 · Prioritized findings report (Part 1)

**Scope reviewed:**
* The repository structure.
* Documentation for Phases 1–8 (`docs/03`–`docs/07`).
* The Java sources, tests and Flyway migrations.
* The Python engine: app, configuration and tests.
* The React app.
* The Keycloak realm export.
* `docker-compose.yml`.
* The running stack.

Documentation claims were checked against code, tests and live behaviour, not taken on trust.

**Priority:** P1 means fix in this phase if safe. P2 means fix if small, otherwise document. P3 means document.

| # | Pri | Area | Finding | Verified how | Outcome |
|---|---|---|---|---|---|
| F1 | P1 | Database | The Core API connects as the PostGIS container's `POSTGRES_USER`, which is a **superuser** (`rolsuper = t`). A superuser can disable the append-only audit triggers. | `pg_roles` query in the container | Least-privilege role script, a Flyway owner/runtime split and an IT were added; activation is opt-in (see Security H1) |
| F2 | P1 | Engine | `HOST` defaulted to `0.0.0.0` while the engine has no authentication. The running instance happened to be on loopback only because of its command line. | `app/core/config.py`, process command line | Default is now `127.0.0.1` |
| F3 | P1 | Abuse | No rate limiting. Each 403 writes an audit row, so an authenticated user could flood `audit_events` or the engine. | Code review | Per-user limiter (300 requests and 30 writes per minute), verified live |
| F4 | P1 | Reliability | With PostgreSQL down, every request blocked **30 s**, Hikari's default, which risks exhausting the request threads. | Live outage drill: 30 051 ms | `connection-timeout` 5 s; re-measured at 5.0 s |
| F5 | P2 | Disclosure | `GET /model-info` returned the absolute training-data path, which contains the Windows user name, to the browser. | Live response | Paths reduced to service-relative |
| F6 | P2 | Logging | Engine error logs printed raw request paths, which can contain parcel IDs. | `app/core/exceptions.py` | Route templates are logged instead |
| F7 | P2 | Exposure | Engine `/docs` and `/openapi.json` were always on, and an unused `ALLOWED_ORIGINS="*"` setting suggested wildcard CORS. | Code review | Docs served in development only; the setting was removed (the engine sends no CORS headers) |
| F8 | P2 | Tests | The Java log-scan test banned `30.90`, which can appear in timestamps (known issue 1). | Phase 8 report, code | Replaced with anchored patterns for coordinates, amount, WKT, parcel ID, DB password and JWTs |
| F9 | P2 | UI | The header username wrapped at about 800 px (known issue 2). | Phase 8 report | `truncate`/`whitespace-nowrap`; the notice shrinks first |
| F10 | P2 | Workflow | The decision queue filtered one page client-side, so its counts were "on this page" only (known issue 3). | `PendingDecisionsPage.tsx` | `hasDecision` and multi-value `status` filters added; exact totals |
| F11 | P2 | Frontend | A single 509 kB JS chunk (known issue 4). | Build output | Route-level code splitting; initial chunk 433 kB |
| F12 | P3 | Engine store | The in-memory Python result store is lost on restart (known issue 5). | `app/storage/repository.py`, Java client | No change needed: the Core API calls with `store_result=false` and persists the full response in PostgreSQL. The outage drill shows stored assessments stay readable with the engine down. |
| F13 | P3 | Authorization | There is no ownership scoping: any Loan Officer can decide on an assessment another officer created. Admin can also record credit decisions (segregation of duties). | `Roles.java`, `DecisionService` | Documented (Phase 7 design); decisions stay attributed and audited |
| F14 | P3 | Service auth | The engine trusts the network only; there is no service-to-service token or mTLS. | Docs and code | Documented for production |
| F15 | P3 | Idempotency | `Idempotency-Key` is global, not per user. | `AssessmentService.replay` | Documented, Low: every role can read every assessment anyway |
| F16 | P3 | Features | No paginated parcel list and no dashboard summary endpoint (known issue 3). | Frontend docs | **Not implemented**: the current workflows work without them (exact counts already come from `size=1` totals; parcels are found by ID), so adding them would be feature growth |
| F17 | P3 | Dependencies | `pytest 8.3.4` carries advisory PYSEC-2026-1845 (Unix temp-directory issue, test tooling only). | `pip-audit` | Accepted (Windows dev host, not shipped) |

**Claims confirmed true:**
* JWT validation pins RS256, the exact issuer, the audience, `exp`/`nbf` and `sub`.
* URL rules mirror `@PreAuthorize`, and 403 comes before body validation.
* The audit table is append-only.
* No score is shown unless the status is `COMPLETED`.
* The browser bundle contains no engine URL.
* Officer identity comes from the token.
* `npm audit` reports 0 vulnerabilities.
