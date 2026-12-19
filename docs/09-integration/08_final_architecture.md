# 08 · Final system architecture (end of Phase 9)

```
                         ┌───────────────────────────── developer workstation (all loopback) ────────────────────────────┐
                         │                                                                                                 │
 Officer / Manager /     │   Web app  React 19 · TS · Vite · Tailwind          Keycloak 26.4 (Docker, :8180)               │
 Analyst / Admin ───────▶│   http://localhost:5173                 ◀──OIDC PKCE──▶ realm "kshetrapal", roles LOAN_OFFICER,    │
   (browser)             │   tokens in memory, route-level chunks                  CREDIT_MANAGER, RISK_ANALYST, ADMIN     │
                         │        │ Bearer JWT (RS256)                                     ▲ JWKS (cached)                │
                         │        ▼                                                         │                              │
                         │   Core API  Spring Boot 4 · Java 25  (127.0.0.1:8080) ───────────┘                              │
                         │   ├ RequestLoggingFilter (request id, route templates only)                                    │
                         │   ├ OAuth2 resource server: RS256, iss, aud, exp/nbf, sub                                       │
                         │   ├ UserRateLimitFilter (Phase 9): 300 req / 30 writes per user per minute → 429               │
                         │   ├ URL role rules + @PreAuthorize (Roles.java); 403s audited                                   │
                         │   ├ Parcels · Assessments (idempotent) · Decisions (officer = sub) · Review · Audit · Model info │
                         │   └ AssessmentEngineClient (connect 2 s / read 30 s, 5 MB cap, store_result=false)             │
                         │        │ JDBC (Hikari, 5 s connect timeout)          │ REST JSON (server to server only)        │
                         │        ▼                                             ▼                                          │
                         │   PostgreSQL 18 + PostGIS 3.6 (Docker,          AI & Geospatial Engine  FastAPI · Py 3.13      │
                         │   127.0.0.1:55432)                              (127.0.0.1:8000, no CORS, docs dev-only)       │
                         │   parcels · loan_applications · assessments     indicators (synthetic provider, provenance)    │
                         │   (full engine JSON) · officer_decisions ·      XGBoost 3.0.0-xgboost-f101f302 · SHAP          │
                         │   audit_events (append-only triggers)           reason codes · compatibility checks            │
                         │   API connects as kshetrapal_runtime (H1)          in-memory result cache (unused by Core API)    │
                         └─────────────────────────────────────────────────────────────────────────────────────────────────┘
```

## Responsibilities

| Component | Owns | Never does |
|---|---|---|
| Web app | Screens per role (from `GET /me`), forms, client-side shape checks, Idempotency-Key per assessment attempt | Call the engine; store tokens; decide permissions on its own (the backend enforces them) |
| Keycloak | Users, roles, login, token signing | Business data |
| Core API | Authentication, authorization, validation, geometry checks (PostGIS), persistence, idempotency, audit, rate limits, error mapping | Compute risk; trust identity from headers or bodies; auto-decide loans |
| Engine | Indicators with provenance, model compatibility checks, prediction, SHAP explanation | Authenticate users; persist business records; replace missing real data with synthetic values |
| PostgreSQL/PostGIS | Durable records, constraints, append-only audit | — |

## Request lifecycle: create an assessment

1. **Browser:** `POST /api/v1/assessments` with a Bearer token and an `Idempotency-Key`.
2. **Core API filters:** request ID, then JWT validation, then the rate limit, then the role rule (403 audited),
   then body validation.
3. **Replay check:** an existing key with the same fingerprint returns the stored assessment (200); a different
   body returns 409.
4. **Read transaction:** load the parcel (404 if unknown) and the application terms.
5. **Engine call, outside any transaction.** If it fails: audit `ASSESSMENT_ENGINE_FAILURE` and return 503, 504
   or 502; nothing else is stored.
6. **Write transaction:** loan application, assessment (with the full engine JSON) and the `ASSESSMENT_CREATED`
   audit row, all together. A unique-key race falls back to replay.
7. **Response:** 201 with `risk` only when the status is `COMPLETED`.

## Changes in Phase 9 (architecture preserved)

* Per-user rate-limit filter in the existing security chain.
* `hasDecision` and multi-value `status` filters on the existing list endpoint.
* Least-privilege runtime DB role `kshetrapal_runtime` (active); Flyway and docker-compose use the separate owner account.
* Hikari 5 s connection timeout.
* Engine: loopback default, docs in development only, relative paths in responses, route-template logging.
* Web app: route-level code splitting, decision queue using the server filter, non-wrapping header.

No new services, frameworks or storage technologies were introduced.
