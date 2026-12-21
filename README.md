# Kshetrapal — Farm Risk Intelligence

**Amnex Internal Innovation Hackathon — Kshetrapal · Team Mini Logic**

Officer-facing platform that turns a farm boundary and a loan request into an **explainable risk score** — NDVI + market/road geospatial indicators → calibrated XGBoost probability → SHAP top drivers → plain-language brief, all stored and auditable.

## What's inside

| Component | Stack | Path |
|---|---|---|
| Web app | React 19, MapLibre, keycloak-js, Tailwind v4 | [`frontend/`](frontend/) |
| Core API | Spring Boot 3 (Java 21), Flyway, Spring Security (OIDC), HikariCP | [`services/core-api/`](services/core-api/) |
| AI / Geo Engine | FastAPI, XGBoost/LightGBM, SHAP, rasterio, OpenAI (optional) | [`services/ai-geo-engine/`](services/ai-geo-engine/) |
| Database | PostgreSQL 18 + PostGIS | [`database/`](database/), migrations in `services/core-api/.../db/migration/` |
| Edge + prod stack | nginx (via frontend image) + Docker Compose | [`docker-compose.prod.yml`](docker-compose.prod.yml) |

## Quick start (production profile)

```powershell
$env:PORT="8080"
$env:POSTGRES_PASSWORD="dev-only"
$env:KSHETRAPAL_DB_PASSWORD="dev-only"
$env:KEYCLOAK_DB_PASSWORD="dev-only"
$env:KEYCLOAK_ADMIN_PASSWORD="dev-only"
docker compose -f docker-compose.prod.yml --profile prod up --build
```

Then open `http://localhost:8080`. The web image serves `/`, proxies `/api/*` to the Core API and `/auth/*` to Keycloak; nothing else is published.

## Judge-friendly docs (start here)

1. [BRS — business case](docs/BRS.md)
2. [SRS — scope, roles, NFRs, interfaces](docs/SRS.md)
3. [FRS — numbered requirements (FR-01 … FR-12)](docs/FRS.md)
4. [Architecture — HLD, sequence, ERD, API table](docs/ARCHITECTURE.md)
5. [Testing — traceability matrix + how to run](docs/TESTING.md)

## Deeper references (pre-existing)

Full phase-by-phase design notes live in [`docs/`](docs/) (planning, architecture, data/ML, security, GIS, agricultural intelligence, AI narrative). Deployment notes: [`DEPLOY.md`](DEPLOY.md).

## Roles

Realm roles on Keycloak are mirrored to the UI via `frontend/src/lib/access.ts` and enforced in the API via `services/core-api/.../security/Roles.java`:

- `LOAN_OFFICER` — register parcels, create assessments, record decisions
- `CREDIT_MANAGER` — review decisions, view model info
- `RISK_ANALYST` — indicator & SHAP analysis, model info
- `ADMIN` — everything, plus audit events

## Repo conventions worth knowing

- Every geometry is EPSG:4326; areas are geodesic (`ST_Area(::geography)/10000`).
- `audit_events` is append-only at the DB level (trigger blocks UPDATE/DELETE/TRUNCATE).
- Assessment create requires an `Idempotency-Key` header; duplicate replays return the stored result.
- Narrative service is **disabled** unless `OPENAI_API_KEY` is set — the UI still shows score + SHAP.
