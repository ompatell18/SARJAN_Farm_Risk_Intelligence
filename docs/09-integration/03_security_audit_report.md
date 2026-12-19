# 03 · Security audit report

**Method:**
* Code review of all three services and the realm export.
* Live probes with real tokens for all four roles.
* Database privilege inspection.
* `npm audit` (0 vulnerabilities, production and dev).
* `pip-audit` against the engine's frozen environment.

No secrets were read: no `.env` contents, and passwords were typed by the operator only.

## Review by area

| Area | Observed | Verdict |
|---|---|---|
| Keycloak realm | <ul><li>Brute-force protection on (5 failures).</li><li>Password policy: 12+ characters, not the username or email.</li><li>No self-registration or password reset.</li><li>`kshetrapal-web`: public client, Authorization Code + PKCE S256, no implicit flow, no direct grants, exact redirect URI and web origin.</li><li>`kshetrapal-backend`: confidential, no flows enabled.</li><li>`kshetrapal-dev-cli`: password grant, development only.</li><li>5-minute access tokens; refresh tokens are revoked on use.</li><li>Secrets come from `${ENV}` placeholders.</li></ul> | OK for development; production items in M6 |
| JWT validation | <ul><li>RS256 only, verified against JWKS.</li><li>Exact `iss`; `aud` must contain `kshetrapal-backend`.</li><li>`exp` required, `nbf` checked, 30 s clock skew; `sub` required.</li></ul> 23 unit tests, plus live: a forged token gives 401. | OK |
| Authorization | URL rules plus `@PreAuthorize` on every method; `denyAll` for unknown paths. 403 comes before validation, so validation rules are not revealed. Live matrix: 40 cells plus the unknown path, all as specified. | OK (see M4, M5) |
| Identity and ownership | Officer = token `sub`. A supplied `officerId` that does not match → 403 and audited. Audit actor = `sub` and roles. | OK; no per-officer data scoping (M5) |
| CORS | Explicit origin list (`http://localhost:5173`); GET, POST and OPTIONS only; no credentials; `Retry-After` exposed (new). The engine sends no CORS headers. | OK |
| CSRF and sessions | Stateless (`SessionCreationPolicy.STATELESS`), no cookies, tokens in an Authorization header kept in browser memory only. CSRF protection disabled with that justification. | OK |
| Input validation and SQL | Bean Validation with patterns on IDs, places, soil, crop, season and officer. Geometry checked by PostGIS through a bound parameter. JPA criteria only. Live: an SQL-shaped ID → 400. | OK |
| Errors and logs | Problem+JSON with a stable `code` and `requestId`; no stack traces or messages (`server.error.*` never). The request log records route templates only. Live outage: no host, port, SQL or JDBC text in errors. | OK (engine log fix L2) |
| Secrets | Loaded from environment variables. `.env` is git-ignored in every service. No defaults for credentials (startup fails instead). Frontend: only `VITE_*` non-secrets. | OK |
| Database | Append-only triggers on `audit_events`; CHECK constraints; PostGIS bound to `127.0.0.1`. The app's account was a superuser (H1, now fixed: `kshetrapal_runtime`). TLS to the DB is off (local socket). | H1 |
| Audit integrity | Append-only at the DB level. Verified events record identity, roles, outcome and request ID; no tokens, WKT or amounts (checked live and in SQL). | OK; external write-once shipping not yet done |
| Rate limiting | None before Phase 9 (M1). | Fixed |
| Network binding | Core API `127.0.0.1:8080`; Keycloak, PostGIS and Vite on loopback. **Engine defaulted to `0.0.0.0`** (H2). | Fixed |
| Dependencies | npm: 0. Python: pytest 8.3.4 PYSEC-2026-1845 (L6). Java: no CVE scanner run, because the OWASP plugin needs a full NVD download (L9); Spring Boot 4.1.1 with its managed versions. | See L6, L9 |

## Findings

### Critical
None found.

### High

| ID | Finding | Resolution | Status |
|---|---|---|---|
| H1 | The Core API's runtime DB account is a PostgreSQL **superuser**. Through an injection flaw or a stolen credential it could disable the audit triggers (`ALTER TABLE … DISABLE TRIGGER`, `SET session_replication_role = replica`), drop tables or read other databases. | <ul><li>Added `services/core-api/src/main/resources/db/roles/least_privilege_runtime_role.sql`: role `kshetrapal_runtime` with SELECT/INSERT on business tables (UPDATE only on `loan_applications`), SELECT/INSERT only on `audit_events`, no DELETE, TRUNCATE or DDL. Idempotent; the password is set interactively with `\password`.</li><li>`spring.flyway.user/password` now default to the datasource account but can be the owner (`KSHETRAPAL_DB_MIGRATION_USERNAME/PASSWORD`), so migrations and runtime can use different accounts.</li><li>`LeastPrivilegeRoleIT` proves the role cannot tamper with the audit trail.</li></ul> | **Fixed and active (2026-12-18).** See [10_h1_runtime_db_role.md](10_h1_runtime_db_role.md): the running API connects as `kshetrapal_runtime` (10/10 pool sessions in `pg_stat_activity`), Flyway as the owner; every tampering attempt refused live. |
| H2 | The Python engine has no authentication, and its `HOST` defaulted to `0.0.0.0` (all interfaces). | Default changed to `127.0.0.1`, and `.env.example` and the README updated. The running instance was already on loopback. | Fixed |

### Medium

| ID | Finding | Resolution | Status |
|---|---|---|---|
| M1 | No rate limiting. Any authenticated user could flood the engine (each assessment calls it) or `audit_events` (each 403 is audited). | `UserRateLimitFilter`: per-subject, one-minute windows; 300 requests and 30 writes per user (`KSHETRAPAL_RATE_LIMIT_*`). Runs after token validation and before authorization. Returns 429 `RATE_LIMITED` + `Retry-After` and writes nothing. Live: request 31 → 429 and no audit rows. | Fixed (in-process; a gateway should own distributed limits) |
| M2 | With the DB down, requests held a thread for 30 s (Hikari default), which risks thread exhaustion. | `spring.datasource.hikari.connection-timeout = 5000 ms` (`KSHETRAPAL_DB_CONNECTION_TIMEOUT_MS`). Re-measured at 5.0 s. | Fixed |
| M3 | The engine trusts the network only (no service token or mTLS). | Loopback binding (H2); the browser cannot reach it. Production needs a private network or mTLS. | Documented |
| M4 | Segregation of duties: `ADMIN` can register parcels, run assessments and record credit decisions, and also reads the audit trail and administers users. | Kept as designed in Phase 7. Every admin decision is attributed and audited. Recommend removing `RECORD_DECISION` from ADMIN or adding maker-checker before real use. | Documented (role change would alter the agreed matrix) |
| M5 | No ownership or data scoping: any Loan Officer can view and decide on any assessment, including ones another officer created; there is no branch or region isolation. | Decisions are always the caller's own (`sub`) and audited; one decision per assessment and application is enforced. | Documented (needs a business rule for scoping) |
| M6 | Development-mode infrastructure: Keycloak `start-dev` with H2, plain HTTP everywhere, `kshetrapal-dev-cli` password grant enabled. | All bound to loopback. The production checklist is in `docs/06-security/08_…`. | Documented |

### Low

| ID | Finding | Resolution | Status |
|---|---|---|---|
| L1 | `GET /model-info` returned the absolute dataset path (including the Windows user name) to the browser; the engine health returned the artifact path. | `public_path()` returns service-relative paths; tests added; verified live. | Fixed |
| L2 | Engine exception handlers logged raw request paths (which can contain parcel IDs). | They log route templates. | Fixed |
| L3 | Engine `/docs`, `/redoc` and `/openapi.json` were always on. | `API_DOCS_ENABLED`, default true only when `ENVIRONMENT=development`. | Fixed |
| L4 | Unused `ALLOWED_ORIGINS="*"` setting implied wildcard CORS. | Removed; documented that the engine sends no CORS headers. | Fixed |
| L5 | `Idempotency-Key` uniqueness is global, not per user. | Low impact: a replay only returns an assessment every role may already read; a different body → 409. | Documented |
| L6 | pytest 8.3.4 advisory PYSEC-2026-1845 (Unix `/tmp/pytest-of-{user}`). | Test-only tooling on Windows; upgrade to ≥ 9.0.3 when the test suite is next maintained. | Accepted |
| L7 | The web app has no Content-Security-Policy of its own (the Vite dev server serves it). The API sends a strict CSP. | Add CSP and security headers on the production static host. | Documented |
| L8 | Access-token lifetime of 5 minutes; no instant revocation. | Unchanged design (stateless validation). | Documented |
| L9 | Java dependencies were not scanned with a CVE database this phase. | Run OWASP dependency-check (or the GitHub dependency graph) in CI. | Documented |

## What was deliberately not changed

* Authentication and authorization were not weakened for testing. Live checks used real Keycloak tokens, obtained
  with passwords the operator typed.
* No credentials appear in docs, scripts, evidence or logs. The evidence writer refuses to write a file that
  contains a token-shaped string.
