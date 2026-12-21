# SRS — Kshetrapal Farm Risk Intelligence

## Scope (MoSCoW)

| Priority | In this build | Evidence / notes |
|---|---|---|
| **Must** | Parcel registration (PostGIS, EPSG:4326), assessment via AI/Geo engine, officer decision with override reason, append-only audit, Keycloak role-based access | `V1__baseline_schema.sql`, `AssessmentController`, `DecisionReviewController`, `Roles.java` |
| **Should** | SHAP top-N drivers, model-info endpoint, narrative briefs (officer/farmer/report), idempotent assessment create | `risk.py` + `narrative.py` routers, `Idempotency-Key` header in `endpoints.ts` |
| **Could** | Durable engine-side result repository, approval/reject at the loan-application level, multi-tenant realm config | currently `InMemoryResultRepository` (not durable); loan status stays at `DECISION_RECORDED` — Kshetrapal never decides loans |
| **Won't (hackathon)** | Farmer-facing mobile app, direct core-banking integration, real-time satellite ingestion, production training pipeline | out of scope — model is pre-trained and loaded from `models/LATEST` |

## Users, roles and permissions

Realm roles (Keycloak) are mapped to Spring authorities `ROLE_<name>` by `KeycloakRoleConverter`.

| Role | May open (UI `SCREEN_ACCESS`) | Key backend rules (`Roles.java`) |
|---|---|---|
| `LOAN_OFFICER` | Dashboard, register parcel, assessments (view/new), record decisions, view parcel | `REGISTER_PARCEL`, `CREATE_ASSESSMENT`, `RECORD_DECISION` |
| `CREDIT_MANAGER` | Dashboard, assessments, decision review, model info | `REVIEW_DECISIONS`, `VIEW_MODEL_INFO` |
| `RISK_ANALYST` | Dashboard, assessments, analysis (indicators + SHAP), model info | `VIEW_MODEL_INFO`, `LIST_ASSESSMENTS` |
| `ADMIN` | All screens including parcel management and audit | `VIEW_AUDIT` plus every other rule |

## Non-functional requirements (testable targets)

| ID | Target | Enforced by |
|---|---|---|
| NFR-01 | Engine `/predict` and `/assessment/farm` return within **30 s** (connect ≤ 2 s) | `KSHETRAPAL_ENGINE_READ_TIMEOUT: 30s`, `KSHETRAPAL_ENGINE_CONNECT_TIMEOUT: 2s` in `application.yml` |
| NFR-02 | Core-API response ≤ **2 s** for single-parcel reads; engine round-trip excluded | HikariCP `connection-timeout: 5000 ms`; page size capped at 100 |
| NFR-03 | Mobile-responsive web (React + Tailwind v4) | `frontend/tailwind` + `vite` build; responsive Layout components |
| NFR-04 | Malformed geometry rejected before DB write | Application validates, then DB `ck_parcels_boundary_valid`, `ST_IsValid` |
| NFR-05 | Audit log append-only | PG trigger `audit_events_append_only()` blocks UPDATE/DELETE/TRUNCATE |
| NFR-06 | Secrets never in VCS; runtime uses least-privilege DB role | `least_privilege_runtime_role.sql`; migrations run as owner, app as `kshetrapal_runtime` |
| NFR-07 | Rate limiting on write endpoints | `InMemoryRateLimitStore` (in-memory) or Redis store when `kshetrapal.rate-limit.store=redis` |
| NFR-08 | Idempotent assessment create | `Idempotency-Key` header → `assessments.idempotency_key` UNIQUE + `request_fingerprint` |
| NFR-09 | JSON problem responses (RFC 7807) with stable `code` + `requestId` | `GlobalExceptionHandler`, `RequestLoggingFilter` |

## External interfaces

| Interface | Purpose | Config |
|---|---|---|
| **PostgreSQL 18 + PostGIS** | Business store, parcels as `geometry(MultiPolygon, 4326)` | `database/Dockerfile`, `V1__baseline_schema.sql` |
| **Redis 7** | Optional rate-limit store | `SPRING_REDIS_HOST/PORT`, compose `redis` service |
| **Keycloak 26** | OIDC issuer; realm `kshetrapal`, audience `kshetrapal-backend` | `KSHETRAPAL_SECURITY_ISSUER_URI` |
| **AI/Geo Engine (internal HTTP)** | `/api/v1/assessment/farm`, `/predict`, `/narrative/*` | `KSHETRAPAL_ENGINE_BASE_URL=http://ai-engine:8000` |
| **OpenAI API** | Narrative briefs; disabled if `OPENAI_API_KEY` unset or kill-switch on | `build_narrative_service()` in `services/ai-geo-engine/main.py` |
| **NDVI rasters, markets.geojson, roads.geojson** | Indicator providers — synthetic fallback when unavailable | configured via engine `settings` |
| **MapLibre GL + OSM tiles** | Parcel drawing/preview in web app | `frontend/src/components/map/*` |
