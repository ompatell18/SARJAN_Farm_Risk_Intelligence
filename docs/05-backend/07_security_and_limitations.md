# Security status and known limitations (Phase 6, updated in Phase 7)

## Authentication status (updated in Phase 7)

> **Superseded:** Phase 6 shipped with every endpoint unauthenticated. Since **Phase 7**, every `/api/v1/**`
> endpoint requires a Keycloak access token and enforces per-role rules; only `GET /actuator/health` is
> public. See [`docs/06-security/`](../06-security/01_keycloak_architecture.md):
> [authorization matrix](../06-security/04_authorization_matrix.md),
> [JWT validation](../06-security/05_jwt_validation.md),
> [identity records, limitations and production checklist](../06-security/08_limitations_and_production_checklist.md).

What changed for the topics below:

* Officer identity on decisions comes from the token `sub` (`officer_verified = true`); a caller-supplied
  `officerId` is never trusted.
* Audit events record the authenticated subject, roles, outcome and request id. Phase 6 rows keep
  `actor_id = "unauthenticated"`, `actor_verified = false`, unchanged.
* The server and containers still bind to `127.0.0.1` by default. The API is still **not production-ready**
  (no TLS, development Keycloak, unauthenticated internal engine); see the checklist linked above.

## What is in place

* **Input validation** on every field (Bean Validation: required fields, ranges, lengths, character
  classes, enums); geometry validated with JTS and PostGIS before storage; invalid geometry is rejected,
  never repaired.
* **Parameterized SQL only**: JPA/Criteria queries and a bind-parameter PostGIS query
  (`GeometryMeasurementRepository`); no string-built SQL.
* **Controlled errors**: problem documents with stable codes; stack traces, exception messages, SQL and
  binding errors are disabled in Spring's error output (`server.error.*`) and never put in responses.
* **No secrets in source**: database credentials and the engine URL come from environment variables with
  no defaults; `.env` is git-ignored; tests use generated throwaway credentials.
* **Log hygiene**: no loan amounts, boundaries, coordinates, request bodies or raw parcel ids in request
  paths are logged (parcel references are SHA-256-derived); tested.
* **Decision-support integrity**: no automatic approve/reject anywhere (no such application state exists
  in the schema); a score is never shown or stored unless the engine completed the assessment (enforced
  in the parser, the service, the API mapping and a database constraint); engine disclaimers and the
  synthetic-data flag are always returned.
* **Audit**: append-only `audit_events` (UPDATE/DELETE/TRUNCATE blocked by triggers) for parcel
  registration, assessment creation, engine failures and officer decisions.
* **Engine client hardening**: connect/read timeouts, response size limit, no redirects, strict response
  validation.
* Actuator exposes only `health`, without details.

## Known limitations

* Not authenticated (above). No TLS (expected to be terminated by infrastructure in a later phase).
* One database role for migrations and runtime in local development; production should split them and
  deny UPDATE/DELETE on `audit_events` to the runtime role (the triggers can be dropped by a table owner).
* Without an `Idempotency-Key`, a retried POST creates a second assessment (by design; documented).
* A database failure after a successful engine call loses that engine result (the client retries).
* Parcels cannot be updated or deleted through the API (boundaries are immutable once assessments may
  reference them); a corrected boundary needs a new parcel id.
* The model and all data are synthetic; the Phase 3 model's headline AUC is the 10-split district-held-out mean = 0.800 (fixed-seed split 0.751), **above the
  0.75 target**. Assessments are decision support only and must not be presented as validated credit risk.
* Only the season `RABI_2023_24` is supported by the model. Other seasons are rejected by the engine's
  request validation and returned as 422 `ENGINE_REJECTED_REQUEST` (nothing stored); the backend only checks
  the season format.
* JSONB normalizes whitespace and key order of the stored engine response (values are unchanged).
* Timestamps are UTC (the JVM is pinned to UTC); no time-zone conversion for display.
* On Windows accounts whose temp path uses an 8.3 short name, the JVM needs
  `-Djdk.net.unixdomain.tmpdir=…` (already set for `mvn spring-boot:run` / `mvn test`; see setup doc).
