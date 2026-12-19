# 08 · Identity records, limitations and production checklist

> Keycloak working locally does **not** make Kshetrapal production-secure. This phase adds authentication,
> authorization and trustworthy attribution to the Java API. Deployment hardening is still open (checklist
> below).

## Identity in decisions and audit

**Officer decisions** (`officer_decisions`, Flyway `V2__authenticated_identity.sql`):

* `officer_id` is the Keycloak `sub` from the validated token; `officer_username` is `preferred_username`;
  `officer_roles` holds the roles at decision time; `officer_verified = true`.
* A caller-supplied `officerId` is never used. It is optional and deprecated in the request; any value other
  than the caller's own `sub` or username is refused with 403 `OFFICER_IDENTITY_MISMATCH` and audited.
* A CHECK constraint forbids a verified decision without roles.

**Audit events** (`audit_events`): every event written since Phase 7 records

| Field | Content |
|---|---|
| `actor_id`, `actor_verified` | Token `sub`, `true` |
| `actor_roles` | Kshetrapal roles of the actor |
| `event_type` | `PARCEL_REGISTERED`, `ASSESSMENT_CREATED`, `ASSESSMENT_ENGINE_FAILURE`, `OFFICER_DECISION_RECORDED`, `ACCESS_DENIED` (new) |
| `entity_type`, `entity_id` | Target resource; for 403s `ENDPOINT` + `"METHOD /route/{template}"` (no raw ids from the path) |
| `outcome` | `SUCCESS` / `FAILURE` / `DENIED` |
| `request_id` | Same value as the `X-Request-Id` response header |
| `occurred_at` | Database timestamp |
| `details` | Non-sensitive codes and ids only |

Not stored: tokens, passwords, secrets, emails, names, loan amounts, coordinates. Phase 6's
`officerIdClaimed` detail is no longer written. A test asserts that no audit row contains token-shaped or
password text.

**Phase 6 rows are untouched.** V2 only adds nullable columns, so no row is rewritten and the append-only
triggers stay in force. Old rows keep `actor_id = 'unauthenticated'`, `actor_verified = false`, and NULL
roles and outcome, and `GET /audit-events` shows them exactly so. `IdentityMigrationIT` migrates a database
holding Phase 6 rows from V1 to V2 and compares every column before and after. 401s (no verified identity) are
logged, not audited, so anonymous traffic cannot flood the table. 403s by authenticated users are audited.

## Known limitations

1. **Local Keycloak is development mode**: `start-dev`, plain HTTP, embedded H2 file store, one node.
   It is not suitable for real users.
2. **The Python engine has no authentication.** It relies on binding to loopback (Phase 9: now the default `HOST`) and being reachable only
   by the Core API. Anyone with local network access to port 8000 can call it directly. Production needs
   network isolation (private network or mTLS) or service-to-service tokens.
3. **No HTTPS** anywhere locally. Bearer tokens on plain HTTP are only acceptable on loopback.
4. **No instant revocation.** A disabled user's access token stays valid for up to 5 minutes (stateless
   validation, no introspection).
5. **Manager review is read-only.** `GET /decisions` lets managers review decisions, but there is no
   approve/return workflow, no four-eyes rule on overrides and no per-branch data scoping. Every authorized
   user sees all parcels and assessments; there is no row-level or tenant isolation.
6. **Admin console exposure.** The Keycloak admin console is served by the same Keycloak port. That is fine
   on loopback; in production it must be on a separate, restricted hostname or network.
7. **`kshetrapal-dev-cli` (password grant)** must not exist outside development.
8. **Rate limiting is in-process only** (Phase 9: per-user limits in the Core API, 300 requests and 30 writes per
   minute, `429 RATE_LIMITED`). No WAF and no distributed limits; those belong to the gateway.
9. **Audit is append-only at the database level only.** A database superuser can still alter it; no
   external, tamper-evident log shipping exists yet.
10. **The earlier, unauthenticated Phase 6 API** keeps running if an old process is left up. Restart any
    running Core API on the Phase 7 build.

## Production checklist (not done in this phase)

- [ ] Keycloak in production mode (`start`, optimized build) with PostgreSQL, ≥ 2 nodes, backups.
- [ ] TLS everywhere: Keycloak, Core API and gateway; `sslRequired: all`; HSTS.
- [ ] Fixed public hostname (`KC_HOSTNAME`), admin console on a separate restricted hostname
      (`KC_HOSTNAME_ADMIN`) or private network.
- [ ] Remove `kshetrapal-dev-cli`; delete dev users; real users with MFA (OTP or WebAuthn) for ADMIN and
      CREDIT_MANAGER.
- [ ] Stronger password policy (length, history, expiry per bank policy); review brute-force settings.
- [ ] Secrets from a secret manager (Vault, cloud KMS), not `.env`; rotate the bootstrap admin and disable it
      after creating named admins.
- [ ] Rotate realm signing keys on a schedule (the backend refetches the JWKS on unknown `kid`).
- [ ] Engine reachable only from the Core API (network policy or mTLS); never published.
- [ ] Kong gateway: TLS termination, rate limits, request-size limits, forwarding the bearer token unchanged.
- [ ] `KSHETRAPAL_CORS_ALLOWED_ORIGINS` set to the real frontend origin only. Also set
      `KSHETRAPAL_SECURITY_REQUIRE_CORS=true` so the Core API refuses to start with an empty list (silent
      SPA-cannot-reach-API misconfig would otherwise be caught only at the browser).
- [ ] Per-user rate limit uses a shared store, not in-process: set `KSHETRAPAL_RATE_LIMIT_STORE=redis` and
      configure `SPRING_DATA_REDIS_*`, or enforce the limit at Kong (see `infra/gateway/kong.yml`);
      otherwise the per-minute budget is *per replica*.
- [ ] `KSHETRAPAL_DB_MIGRATION_USERNAME` / `KSHETRAPAL_DB_MIGRATION_PASSWORD` set to the schema owner, distinct
      from the runtime role (startup fails with an unresolved-placeholder error otherwise — by design).
- [ ] Third-party map tiles: review
      [`09_third_party_tile_privacy.md`](09_third_party_tile_privacy.md) and either self-host or
      reverse-proxy before external production launch.
- [ ] Ship audit events to an external, write-once store; alert on spikes of `ACCESS_DENIED`.
- [ ] Data scoping (branch or region) and a maker-checker workflow for overrides, if the bank requires it.
- [ ] Penetration test and threat-model review before any real borrower data is processed.
