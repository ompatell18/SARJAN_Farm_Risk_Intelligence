# 05 · Performance and reliability report

## Environment and method

| Item | Value |
|---|---|
| Machine | Single developer workstation: Windows 11 (10.0.26300), AMD64, 12 logical CPUs |
| Services | Core API on JDK 25 (`mvn spring-boot:run`, dev launcher with `-XX:TieredStopAtLevel=1`); engine on uvicorn, one worker, Python 3.13.17; PostgreSQL 18.6 + PostGIS 3.6 and Keycloak 26.4 in Docker Desktop. All on loopback. |
| Client | `tools/phase9/live_verify.py`: Python `urllib` on the same host; wall-clock per request with `time.perf_counter`. One request at a time unless marked concurrent. |
| Data | Synthetic Phase 2 pilot parcels. Database at measurement time: 5 parcels, 24 assessments, 4 decisions, 58 audit events. |
| DB timings | `EXPLAIN (ANALYZE)` inside the container |
| When | 2026-12-17, 12:34–12:41 UTC. Raw numbers: `evidence/live_verification_20261217T123441Z.json` |

These are **single-workstation, small-data** figures. They show that the integration adds little overhead; they
are **not** capacity or production SLA numbers. Writes were paced to stay under the per-user rate limit, so the
limiter did not distort the timings.

## Response times (ms)

| Operation | n | p50 | p95 | max |
|---|---|---|---|---|
| Parcel lookup `GET /parcels/{id}` | 30 | 25.8 | 36.6 | 38.0 |
| Assessment list `GET /assessments?size=20` | 20 | 17.2 | 40.6 | 44.1 |
| Assessment detail `GET /assessments/{id}` (full engine JSON) | 20 | 36.4 | 48.6 | 51.2 |
| Parcel registration (single) | 1 | 111.4 | | |
| Assessment creation, first of the run (single) | 1 | 240.1 | | |
| Assessment creation, sequential (browser path: API → engine → DB) | 10 | 67.0 | 105.8 | 105.8 |
| Risk engine direct `POST /assessment/farm` (server-side, wall) | 20 | 24.4 | 49.1 | 52.4 |
| Risk engine reported `processing_ms` | 20 | 20.4 | 22.9 | 35.4 |

**What the numbers say:**
* An assessment through the API costs about 67 ms. About 24 ms of that is the engine (indicators, XGBoost and
  SHAP); the rest is validation, the two transactions, the audit write and the JSON storage.
* The first call after a restart is slower (240 ms) because of warm-up.

## Database queries (`EXPLAIN ANALYZE`)

| Query | Execution | Planning | Plan |
|---|---|---|---|
| Newest 20 assessments | 0.134 ms | 0.495 ms | Limit over index |
| Assessments of a parcel (join) | 0.100 ms | 0.731 ms | Limit |
| Audit events of an actor | 0.062 ms | 0.674 ms | Limit over `ix_audit_events_actor` |
| Parcel by ID | 0.046 ms | 0.327 ms | Index Scan |

Indexes exist for every list filter (V1/V2), so query cost is negligible at this size.

## Multiple assessment requests

| Test | Result |
|---|---|
| 8 concurrent distinct assessments | 8 × 201, distinct IDs. Per request p50 244 ms, max 261 ms. **Batch wall time 272 ms.** The single-worker engine serialises the work. |
| 8 concurrent duplicates with the same `Idempotency-Key` | Exactly one 201, seven 200 with the same ID, one database row (the unique constraint plus the replay-on-conflict path) |

## Timeouts, retries and outages

| Scenario | Behaviour (measured) |
|---|---|
| Engine timeouts (configured) | Connect 2 s, read 30 s (`KSHETRAPAL_ENGINE_*`). Timeout → 504 `ENGINE_TIMEOUT`, nothing stored (`AssessmentEngineClientTest`). The browser timeout is 45 s. |
| Retries | The Core API does not retry the engine automatically (no hidden duplicate work). The web app retries with the **same** Idempotency-Key, so a retry can never create a second assessment. |
| Engine down | 503 `ENGINE_UNAVAILABLE` in **63 ms** (fail fast), audited, stored data still readable |
| Engine restart to ready (model loaded) | **4.6 s** |
| PostgreSQL down, before the fix | Each request waited **30 051 ms** and then returned 500 |
| PostgreSQL down, after the fix (Hikari `connection-timeout` 5000 ms) | `/actuator/health` → 503 in **5.03 / 5.06 / 5.02 s**. This was measured on the health endpoint (no token needed); API calls use the same pool timeout. |
| PostgreSQL restart to API recovery (no Core API restart) | **5.3 s** in the live drill; **4 s** in the re-measurement |
| Core API restart | Data persisted. Phase 8 assessments are still listed after two restarts. Startup takes about 20–40 s with `mvn spring-boot:run`. |

## Frontend initial load

| Build | Initial JS | gzip | CSS |
|---|---|---|---|
| Phase 8 (single chunk) | 509.1 kB | ~154 kB | 34.6 kB |
| **Phase 9 (route-level splitting)** | **432.7 kB** | **134.8 kB** | 34.5 kB (6.8 kB gzip) |

**What remains in the initial chunk:** React, React Router, TanStack Query, keycloak-js and the shell plus the
dashboard. Each other screen is a 0.2–11 kB chunk that loads after the role guard has passed.

**Possible next step (not done):** splitting the remaining vendor code would bring little gain, because it is
needed before the first screen renders.
