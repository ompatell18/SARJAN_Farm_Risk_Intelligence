# Kshetrapal Core API: architecture (Phase 6)

> **Phase 7:** endpoints require a Keycloak access token with per-role rules (see
> [docs/06-security](../06-security/01_keycloak_architecture.md)). Still not production-ready (see
> [07_security_and_limitations.md](07_security_and_limitations.md)). All data is synthetic.

## Responsibilities

| Component | Owns | Does not own |
|---|---|---|
| **Python AI/geo engine** (`services/ai-geo-engine`, FastAPI) | agricultural indicators, model input validation, XGBoost prediction, SHAP explanations, reason codes, provenance, disclaimers | durable storage, loan workflow, officer decisions |
| **Java core API** (`services/core-api`, Spring Boot 4.1 / Java 25) | parcels (validated PostGIS geometry), loan applications, stored assessments, officer decisions, audit trail, pagination/filtering, controlled errors | any agricultural calculation, prediction or explanation |
| **PostgreSQL 18 + PostGIS 3.6** | durable business data, schema rules (constraints, append-only audit) | — |

The Java service never computes, adjusts, defaults or re-bands a score. It copies the engine's numbers into
indexed columns for filtering and keeps the complete engine response in JSONB.

## Packages (`com.kshetrapal.coreapi`)

| Package | Contents |
|---|---|
| `config` | `AppConfig` (RestClient with timeouts, Clock), typed properties (`AssessmentEngineProperties`, `ApiProperties`, `GeometryProperties`), `RequestLoggingFilter` (request id + one log line per request) |
| `controller` | `ParcelController`, `AssessmentController`: HTTP mapping and request validation only |
| `service` | `ParcelService`, `GeometryValidator`, `AssessmentService`, `DecisionService`, `AssessmentMapper`, `LogSafe` |
| `client` | `AssessmentEngineClient` (HTTP), `EngineResponseParser` (contract validation), `EngineAssessmentRequest`, `EngineAssessment`, `EngineException` |
| `repository` | Spring Data JPA repositories + `GeometryMeasurementRepository` (parameterized PostGIS query) |
| `entity` | JPA entities and enums (never returned by the API) |
| `dto` | request/response records with Bean Validation |
| `exception` | `ApiException`, `GlobalExceptionHandler` (RFC 9457 problem details) |
| `audit` | `AuditService`, `ActorProvider` (implemented by `security.JwtActorProvider` since Phase 7) |

## Request flow: `POST /api/v1/assessments`

```
client ──► RequestLoggingFilter (X-Request-Id, MDC)
       ──► AssessmentController (@Valid body)
       ──► AssessmentService.create
             1. Idempotency-Key? ── stored with same fingerprint ──► 200 replay (no engine call)
                                 └─ stored with other fingerprint ─► 409
             2. tx#1 (read-only work): load parcel (404), load application if re-assessment (404/409)
             3. NO transaction: AssessmentEngineClient.assess ──► Python POST /api/v1/assessment/farm
                    │  transport error / timeout / 5xx / bad body / FastAPI 422
                    └──► audit ASSESSMENT_ENGINE_FAILURE (own tx) ──► 503 / 504 / 502 / 422, nothing else stored
             4. EngineResponseParser validates the response (status vs HTTP code, score only when completed, …)
             5. tx#2: insert/update loan_application, insert assessment (+ full JSONB), audit ASSESSMENT_CREATED
       ◄── 201 Created (COMPLETED, PARTIALLY_AVAILABLE or engine-reported FAILED)
```

## Consistency approach (no distributed transaction)

There is no transaction spanning the engine and the database, and none is claimed.

* The engine call is made **outside** any database transaction (no connection is held while waiting).
* The engine is called with `store_result=false`; for the backend it is a stateless function.
* All writes for one assessment (application, assessment, audit event) commit **atomically in one local
  transaction**, and only after a valid engine response.
* Failure cases:
  * engine fails → no application/assessment row; one `ASSESSMENT_ENGINE_FAILURE` audit row (separate tx);
  * database write fails after a successful engine call → the engine result is discarded, the client gets
    an error and may retry (re-running the engine is safe: it is deterministic for the same input).
* Duplicates: without an `Idempotency-Key`, every POST is a new assessment by design (re-assessment is a
  legitimate business action and the history is kept). Clients that may retry should send an
  `Idempotency-Key`; replays return the stored record. Two concurrent requests with the same new key may
  both call the engine, but the unique constraint lets only one be stored; the other returns the winner.
* A decision recorded while a re-assessment of the same application is in flight is detected inside
  tx#2 and the re-assessment is refused (409).

## Configuration

Everything environment-specific comes from environment variables (see
[05_environment_and_local_setup.md](05_environment_and_local_setup.md)). The database URL, user, password
and the engine URL have **no defaults**: the service refuses to start without them.

## Logging

Plain-text console logs with the request id in every line (`LOGGING_STRUCTURED_FORMAT_CONSOLE=ecs`
switches to JSON). Logged: HTTP method, route template, status, duration, engine outcome/status/error code,
assessment ids, SHA-256-derived parcel references. Never logged: loan amounts, boundaries, coordinates,
raw parcel ids in request paths, request/response bodies, credentials. A test asserts this.
