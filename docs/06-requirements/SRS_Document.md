# Software Requirements Specification (SRS)

## Explainable Farm Credit & Risk Intelligence — Kshetrapal, Use Case 29

| Field | Value |
|---|---|
| Document ID | Kshetrapal-UC29-SRS |
| Problem statement ID | Kshetrapal-2027-T06-UC29 |
| Business unit / aligned product | Agriculture BU (Agri Finance) / Agrogate Finance |
| Document type | Software Requirements Specification (IEEE 29148-style structure) |
| Version | 1.0 |
| Status | Issued for jury review |
| Date | 17 December 2026 |
| Companion documents | `FRS_Document.md` (functional detail), `Requirements_Traceability_Matrix.md` |

---

## 1. Document Control

### 1.1 Revision history

| Version | Date | Description | Author |
|---|---|---|---|
| 0.1 | 17-Dec-2026 | Repository analysis (source code, schema, tests, phase reports) | Project team |
| 1.0 | 17-Dec-2026 | First issue: requirements reconciled with the implementation at the end of Phase 9 | Project team |

### 1.2 Basis of this document

Every requirement in this SRS was checked against the repository as it stood at the end of build Phase 9
(hardening and integration). The sources inspected were:

| Area | Source inspected |
|---|---|
| Official brief | `1797450008679-8phw8z.pdf` (UC29 problem statement, 3 pages) |
| Core API (Java) | `services/core-api/src/main/java/com/kshetrapal/coreapi/**`, `application.yml`, `pom.xml` |
| Database | Flyway migrations `V1__baseline_schema.sql`, `V2__authenticated_identity.sql`; `db/roles/least_privilege_runtime_role.sql` |
| AI & Geospatial Engine (Python) | `services/ai-geo-engine/app/**`, `main.py`, `requirements.txt`, model artefacts `models/3.0.0-xgboost-f101f302/` |
| Web application | `frontend/src/**`, `package.json` |
| Identity | `infra/keycloak/import/kshetrapal-realm.json` |
| Tests | 207 Java, 298 Python and 91 frontend tests (counts from the Phase 9 regression report) |
| Evidence | `docs/09-integration/evidence/live_verification_20261217T123441Z.json` (116/116 live checks) |
| Existing documentation | `docs/03-data-and-ml`, `docs/04-application`, `docs/05-backend`, `docs/06-security`, `docs/07-frontend`, `docs/09-integration` |

### 1.3 Status vocabulary

Throughout this SRS, the FRS and the traceability matrix, every capability carries one of these statuses:

| Status | Meaning |
|---|---|
| **Implemented** | Present in source code and covered by at least one automated test or the recorded live verification |
| **Partial** | Present, but with a stated gap (target not met, verified on a sample, not exposed to users, or synthetic-only) |
| **Not implemented** | Requested by the brief or a reasonable expectation, but absent from the repository |
| **TBD** | Information needed to state the requirement or its result is not available in the repository |

A capability mentioned only in a plan or a "next step" note is never reported as implemented.

---

## 2. Introduction

### 2.1 Purpose

This SRS defines what the *Explainable Farm Credit & Risk Intelligence* system (hereafter **Kshetrapal** or "the
system") must do and the qualities it must have. It records which requirements the current build satisfies.
It is written for:

* the Kshetrapal jury, who assess completeness and quality;
* the Agri Finance business unit, who own the problem;
* engineers who will connect the system to the Agrogate Finance product if it is selected.

The detailed, module-by-module behaviour (inputs, processing, validation, error handling, API contracts and
acceptance criteria) is in the companion **FRS**. This SRS states requirements at the system level and does not
repeat that detail.

### 2.2 Document conventions

* Requirement identifiers: `FR-nnn` (functional, defined in the FRS), `NFR-<area>-nn` (non-functional),
  `DR-nn` (data), `SR-nn` (security and privacy), `AIR-nn` (AI/ML), `XFR-nn` (explainability and fairness),
  `AC-nn` (acceptance criteria).
* The brief's own requirement IDs are written `UC29-FR-001` to `UC29-FR-005`. This avoids confusion with the
  FRS numbering.
* "Shall" marks a mandatory requirement and "should" a desirable one.
* API paths are relative to the Core API base URL (`http://127.0.0.1:8080` in local development) unless they
  are marked *engine*.

### 2.3 Intended audience and reading guide

| Reader | Recommended sections |
|---|---|
| Jury / business stakeholders | 3, 4, 5, 6, 14, 15, 17 |
| Architects | 8, 9, 10, 11, 12 |
| Data scientists | 13, 14 |
| Security reviewers | 11.2, 12 |
| Test engineers | 15 and the traceability matrix |

---

## 3. Project Overview

### 3.1 Problem statement

> *"Lenders lack objective, explainable farm-level risk indicators for credit decisions. Manual assessment with
> limited data."* — UC29 brief, section 01

Agricultural lenders appraise small-farm credit mostly by hand: field visits, land records and the officer's
judgement. There is little objective evidence of how a parcel has performed over several seasons. A credit
officer cannot easily see crop vigour, irrigation, drought exposure or market access, or how these combine into
risk. Assessments are slow, field visits are costly, and decisions vary between officers.

### 3.2 Solution summary

Kshetrapal is a **decision-support** system. For a registered farm parcel and a set of proposed loan terms it:

1. validates and stores the parcel boundary (PostGIS, EPSG:4326, geodesic area);
2. computes agricultural indicators over **five history seasons** (Kharif 2021 to Kharif 2023): crop vigour and
   NDVI, irrigation, rainfall and drought, temperature and heat stress, and market and road access, each with
   provenance;
3. produces a **risk probability, a 0–100 score and a Low / Medium / High band** from an XGBoost model, or
   withholds the score with a reason when the data are insufficient;
4. explains every score with **SHAP contributions and controlled reason codes**;
5. lets a **human loan officer record the decision**. An override needs a reason;
6. gives credit managers, risk analysts and administrators role-specific views: decision review, an analysis
   workspace, model information, a portfolio summary and the audit trail.

Kshetrapal **never approves or rejects a loan**. The schema has no approval state on a loan application, and every
response carries a decision-support notice.

### 3.3 Business value (from the brief)

| Success measure (brief §06) | Target | Status in this build |
|---|---|---|
| Assessment time per application | ≤ 10 min desk review | **TBD** — no user timing study. The system's own processing is about 67 ms per assessment (p50, one workstation; §11.1) |
| Model AUC (synthetic) | ≥ 0.75 | **Met** — headline is the **mean test ROC-AUC over 10 district-held-out splits = 0.800** (σ 0.037, range 0.74–0.86). Fixed-seed split (secondary point estimate) = 0.751; validation = 0.823 (§13.5) |
| Scores with reason codes | 100% | **Met by design and test** — a completed assessment without an explanation is rejected (§14) |
| Field visits avoided | Indicative 30% for low-risk | **TBD** — not measurable without real operations data |

### 3.4 Project objectives

| ID | Objective | Status |
|---|---|---|
| OBJ-1 | Provide objective, parcel-level agricultural indicators from geospatial and agricultural data | Implemented (synthetic data only) |
| OBJ-2 | Provide a calibrated, explainable risk estimate per application | Implemented; AUC target met (10-split mean 0.800) |
| OBJ-3 | Keep the human officer as the decision-maker, with accountable override capture | Implemented |
| OBJ-4 | Give portfolio-level visibility to managers and analysts | Partial (aggregates only, no map) |
| OBJ-5 | Be secure by default: sign-in, server-side permissions, no secrets in code, audit | Implemented (local environment; production checklist open) |
| OBJ-6 | Be honest about data: never present synthetic data as real | Implemented |

---

## 4. Scope

### 4.1 In scope (built)

| Brief module | Name | Build status |
|---|---|---|
| DOM-01 | Parcel Registry | Implemented: lookup by ID, boundary validation. Map lookup **not implemented** |
| DOM-02 | Agri Indicator Engine | Implemented: NDVI seasons, irrigation, drought and weather, market access (synthetic data) |
| DOM-03 | Risk Scoring Model | Implemented: gradient boosting (XGBoost), score bands, not-scorable handling |
| DOM-04 | Explainability & Fairness | SHAP reason codes implemented. Fairness report produced offline; **not shown in the UI or API** |
| DOM-05 | Officer Decision Desk | Implemented: risk card (assessment detail), decision and override capture |
| DOM-06 | Portfolio Risk | Partial: aggregates on the dashboard. **Portfolio map not implemented** |

Cross-cutting capabilities that were built: authentication (Keycloak OIDC with PKCE), role-based access control
(4 roles), an append-only audit trail, idempotent assessment creation, per-user rate limiting and RFC 9457
error responses.

### 4.2 Out of scope (by the brief)

* Automated loan rejection or approval. **Enforced**: there is no approval state, and decisions are human only.
* Real borrower data. **Enforced**: only synthetic Phase 2 pilot data are used.

### 4.3 Not implemented (in the brief or expected, but absent)

| Item | Source of expectation |
|---|---|
| Locate parcel **by map**; boundary map view | Brief UC29-FR-001, DOM-01 |
| **Portfolio map** | Brief DOM-06, demo step 5 |
| Fairness report visible in the application | Brief DOM-04 ("Fairness report") |
| What-if analysis | Brief "If time permits" |
| Paginated parcel list and attribute search | Expected; `GET /api/v1/parcels` list does not exist |
| Geographic and exposure aggregates (by district, by loan amount) | Expected for portfolio risk |
| Maker-checker approval of overrides; branch or ownership scoping | Brief common modules (Workflow & Approval) |
| API gateway (Kong/APISIX), Kafka, Valkey, MinIO, GeoServer | Brief §05 platform. The `infra/gateway` and `infra/geoserver` folders are empty |
| Container images for the application services, Helm charts, CI/CD pipeline, SonarQube/Trivy scans | Brief §05 DevOps. No Dockerfile, Helm chart or pipeline file exists |
| Deployment on the hackathon server | Brief rule 3. **TBD**: no deployment descriptor or evidence in the repository |
| Real Sentinel-2 NDVI, real weather or drought indices | Brief §05 data. The raster pipeline exists, but no real data have been processed |
| Fairlearn library | Brief §05 tools. Fairness metrics are implemented in-house (`app/training/fairness.py`) |

---

## 5. System Boundaries and Context

### 5.1 System context diagram

```mermaid
flowchart LR
    LO([Loan Officer])
    CM([Credit Manager])
    RA([Risk Analyst])
    AD([Administrator])
    subgraph Kshetrapal["Kshetrapal system boundary"]
        WEB[Web application<br/>React + TypeScript]
        API[Core API<br/>Java 25 / Spring Boot 4]
        ENG[AI & Geospatial Engine<br/>Python 3.13 / FastAPI]
        DB[(PostgreSQL 18<br/>+ PostGIS 3.6)]
    end
    KC[Keycloak 26.4<br/>Identity provider]
    DATA[/Synthetic Phase 2 pilot data<br/>optional NDVI GeoTIFF catalog<br/>optional market/road GeoJSON/]
    AGRO[Agrogate Finance product<br/>future integration — not connected]
    LO & CM & RA & AD -->|HTTPS browser| WEB
    WEB -->|OIDC Authorization Code + PKCE| KC
    WEB -->|REST + Bearer JWT| API
    API -->|JWKS public keys| KC
    API -->|REST JSON, server-to-server| ENG
    API -->|JDBC| DB
    ENG -->|file read| DATA
    API -. not implemented .- AGRO
```

### 5.2 Boundary statements

* The **browser talks only to the Core API and Keycloak**. The engine sends no CORS headers and binds to
  loopback by default (`HOST=127.0.0.1`).
* The **engine is stateless for the business**. The Core API calls it with `store_result=false`, and the
  complete engine response is persisted by the Core API in `assessments.engine_response` (JSONB).
* **Keycloak owns users and credentials.** Kshetrapal stores only the token subject (`sub`), the username and the
  roles held when an action was taken.
* **No external live data service is called.** All indicator inputs come from local files: the synthetic
  dataset, and optionally an NDVI raster catalog or market and road GeoJSON layers.
* **Integration with Agrogate Finance** is out of the build's scope. The brief requires a standalone system
  that connects only after selection.

---

## 6. Stakeholders and User Classes

### 6.1 Stakeholders

| Stakeholder | Interest |
|---|---|
| Agri Finance business unit (problem owner) | Faster, more objective, explainable credit appraisal |
| Loan officers | A clear risk card with reasons. Keep decision authority |
| Credit managers | Oversight of officer decisions and overrides |
| Risk analysts | Model transparency, indicator inspection, portfolio view |
| Administrators | Platform integrity, audit, parcel administration |
| Farmers (indirect) | Fair, explainable treatment. No automated rejection |
| Kshetrapal jury | Working, documented, secure, honest solution |

### 6.2 User classes and roles

Roles are Keycloak realm roles in realm `kshetrapal`. Only these four become application authorities
(`security/Roles.java`).

| Role | Typical user | Main capabilities |
|---|---|---|
| `LOAN_OFFICER` | Branch credit officer | Register parcels, create assessments, record decisions, view parcels and assessments |
| `CREDIT_MANAGER` | Supervisor | Review officer decisions and overrides, view assessments and model information |
| `RISK_ANALYST` | Portfolio and model analyst | Indicators and SHAP workspace, compare assessments, model information |
| `ADMIN` | Platform administrator | All of the above, plus the audit trail and parcel management |

A user with a valid token but no Kshetrapal role can call only `GET /api/v1/me`. The web application then shows no
navigation.

---

## 7. Operating Environment

| Item | Verified environment |
|---|---|
| Host | Single developer workstation, Windows 11, all services on loopback |
| Containers | Docker Desktop: `postgis/postgis:18-3.6` and Keycloak 26.4 (`services/core-api/docker-compose.yml`) |
| Core API | JDK 25, started with `run-local.ps1` (Maven `spring-boot:run`) on `127.0.0.1:8080` |
| Engine | Python 3.13 virtual environment, `uvicorn`, `127.0.0.1:8000` |
| Web application | Vite dev server, `http://localhost:5173` |
| Keycloak | `127.0.0.1:8180`, realm import `infra/keycloak/import/kshetrapal-realm.json` |
| Browser | Current evergreen browsers (Chromium-based verified) |

**Production environment: TBD.** There are no Dockerfiles for the three application services, no Kubernetes or
Helm manifests and no CI pipeline in the repository.

---

## 8. Technology Stack

| Layer | Technology (version from build files) | Brief requirement | Conformance |
|---|---|---|---|
| Backend | Java 25, Spring Boot 4.1.1 (webmvc, validation, data-jpa, restclient, flyway, actuator, security, oauth2-resource-server), Hibernate Spatial, JTS | Java 25 LTS + Spring Boot 4 | Yes |
| Frontend | React 19, TypeScript 7, Vite 8, Tailwind CSS 4, React Router 8, TanStack Query 5, keycloak-js 26, lucide-react | Angular or React with TypeScript | Yes |
| Database | PostgreSQL 18 + PostGIS 3.6, Flyway migrations | PostgreSQL 18 with PostGIS | Yes |
| AI & analytics | Python 3.13, FastAPI 0.168.1, Pydantic 2.14, XGBoost 3.4.1, LightGBM 4.7.0, SHAP 0.54.1, scikit-learn 1.10, pandas 3.1, NumPy 2.5, rasterio 1.5.2, Shapely 2.2, pyproj 3.8 | Python 3.13 + FastAPI, only for AI and geospatial | Yes |
| Fairness tooling | In-house metrics (`app/training/fairness.py`) | Fairlearn | Deviation |
| Identity | Keycloak 26.4 (OIDC, PKCE S256, RS256 tokens) | Keycloak | Yes |
| Platform | — | API gateway, Kafka, Valkey, MinIO, GeoServer | Not implemented |
| DevOps | Docker Compose (database and Keycloak only) | Docker, Kubernetes, Helm, CI, Prometheus/Grafana, Vault, SonarQube, Trivy | Partial (Docker Compose only) |
| Testing | JUnit 5, Spring Boot Test, Testcontainers (PostGIS, Keycloak); pytest; Vitest 5, Testing Library, MSW 3 | Test automation | Yes |

---

## 9. Overall System Architecture

### 9.1 High-level architecture

```mermaid
flowchart TB
    subgraph Client["Presentation tier"]
        UI["Web app (React 19 / TS)<br/>role-based screens · tokens in memory<br/>route-level code splitting"]
    end
    subgraph Identity
        KC["Keycloak 26.4<br/>realm kshetrapal · 4 roles<br/>clients: kshetrapal-web (PKCE), kshetrapal-backend (audience)"]
    end
    subgraph Core["Business tier — Core API (Spring Boot 4, Java 25)"]
        F1["RequestLoggingFilter<br/>X-Request-Id"]
        F2["OAuth2 resource server<br/>RS256 · iss · aud · exp/nbf · sub"]
        F3["UserRateLimitFilter<br/>300 req / 30 writes per user per min"]
        F4["URL rules + @PreAuthorize (Roles.java)"]
        S1["ParcelService + GeometryValidator"]
        S2["AssessmentService<br/>idempotency · engine call outside TX"]
        S3["DecisionService<br/>override rule"]
        S4["DecisionReview · AuditQuery · ModelInfo"]
        AU["AuditService (append-only)"]
        EC["AssessmentEngineClient<br/>2 s connect · 30 s read · 5 MB cap"]
    end
    subgraph AI["Analytics tier — AI & Geospatial Engine (FastAPI)"]
        IND["Indicator engine<br/>vegetation · weather · irrigation · market"]
        MI["Model-input & compatibility checks"]
        SC["Risk model service<br/>XGBoost 3.0.0-xgboost-f101f302"]
        EX["SHAP TreeExplainer + reason codes"]
        PR["Providers: synthetic records ·<br/>NDVI raster catalog · vector layers"]
    end
    DB[("PostgreSQL 18 + PostGIS<br/>parcels · loan_applications · assessments ·<br/>officer_decisions · audit_events")]
    UI --> KC
    UI --> F1 --> F2 --> F3 --> F4
    F4 --> S1 & S2 & S3 & S4
    S1 & S2 & S3 --> AU
    S2 --> EC --> IND
    IND --> PR
    IND --> MI --> SC --> EX
    S1 & S2 & S3 & S4 & AU --> DB
    F2 -. JWKS .-> KC
```

### 9.2 Architectural decisions

| Decision | Rationale |
|---|---|
| Python only behind the Java API | Brief rule 4: Python is for AI and geospatial work. The engine has no user-facing surface |
| The engine is called **outside** a database transaction | No transaction is held open while the engine runs. Business rows and their audit event are written together in one local transaction after a valid response |
| The full engine response is stored unmodified (JSONB) | Reproducibility and audit: the officer's view can always be re-derived |
| A score exists only for `COMPLETED` assessments (database CHECK) | Defence in depth against displaying a withheld score |
| Identity only from the validated token | Prevents spoofing through request headers or body fields |
| The audit table is append-only (triggers) | Tamper evidence for regulatory review |

### 9.3 Main user workflow

```mermaid
sequenceDiagram
    actor LO as Loan Officer
    participant UI as Web app
    participant KC as Keycloak
    participant API as Core API
    participant ENG as Engine
    participant DB as PostgreSQL/PostGIS
    LO->>UI: Sign in
    UI->>KC: Authorization Code + PKCE
    KC-->>UI: Access token (RS256, 300 s)
    UI->>API: GET /api/v1/me
    API-->>UI: subject, username, roles
    LO->>UI: Register parcel (WKT boundary)
    UI->>API: POST /api/v1/parcels
    API->>DB: Validate (JTS + PostGIS), store, audit PARCEL_REGISTERED
    LO->>UI: New assessment (parcel + loan terms)
    UI->>API: POST /api/v1/assessments (Idempotency-Key)
    API->>ENG: POST /api/v1/assessment/farm (store_result=false)
    ENG-->>API: indicators + prediction + SHAP + provenance
    API->>DB: loan_application + assessment + audit (one TX)
    API-->>UI: 201 AssessmentResponse
    LO->>UI: Review risk card, record decision
    UI->>API: POST /api/v1/assessments/{id}/decision
    API->>DB: officer_decision (override rule) + audit
    API-->>UI: 201 DecisionResponse
```

---

## 10. External Interfaces

### 10.1 User interfaces

| Screen (route) | Roles | Purpose |
|---|---|---|
| Dashboard (`/`) | All | Role-aware totals, band distribution, recent assessments, quick actions |
| Register parcel (`/parcels/new`) | Loan Officer, Admin | Boundary WKT entry with client-side checks |
| Parcel management (`/parcels`) | Admin | Lookup by ID, link to registration |
| Parcel detail (`/parcels/:parcelId`) | All | Stored parcel record |
| New assessment (`/assessments/new`) | Loan Officer, Admin | Five-step wizard: parcel, loan terms, review, submit, result |
| Assessment history (`/assessments`) | All | Filtered, paginated list |
| Assessment detail (`/assessments/:id`) | All | Eight sections: overview, parcel and terms, indicators, risk, explanation, provenance, warnings, model |
| Record decision (`/assessments/:id/decision`) | Loan Officer, Admin | Decision form with override rule and confirmation |
| Pending decisions (`/decisions/pending`) | Loan Officer, Admin | Queue of undecided, decidable assessments |
| Decision review (`/decisions`) | Credit Manager, Admin | Filter decisions by officer, type, override, date |
| Indicators & explanations (`/analysis`) | Risk Analyst, Admin | Analyse one completed assessment or compare two |
| Model information (`/model`) | Risk Analyst, Credit Manager, Admin | Model version, metrics, synthetic-data warning |
| Audit events (`/audit`) | Admin | Read-only audit trail with filters |

Screenshots of the live Loan Officer workflow are in `docs/07-frontend/screenshots/` (13 images).

### 10.2 Software interfaces

| Interface | Protocol / format | Direction |
|---|---|---|
| Core API REST (`/api/v1/**`) | HTTPS/HTTP JSON; errors `application/problem+json` (RFC 9457) | Web app → Core API |
| Keycloak OIDC | OpenID Connect; JWKS for RS256 keys | Web app ↔ Keycloak; Core API → Keycloak (JWKS) |
| Engine REST (`/api/v1/assessment/farm`, `/api/v1/model/info`) | HTTP JSON | Core API → Engine only |
| Database | JDBC (HikariCP, 5 s connection timeout); Flyway | Core API → PostgreSQL |
| Data files | CSV/Parquet (synthetic), GeoTIFF + `catalog.json` (NDVI), GeoJSON (markets, roads) | Engine reads locally |
| Health | `GET /actuator/health` (Core API, public, no details); `GET /health`, `/api/v1/health` (engine) | Operators |

### 10.3 Hardware interfaces

None. No device integration exists.

### 10.4 Communication interfaces

The Core API accepts only `Authorization: Bearer`, `Content-Type`, `Idempotency-Key` and `X-Request-Id` headers
from browsers (CORS allow-list), and exposes `Location`, `X-Request-Id`, `WWW-Authenticate` and `Retry-After`.
CORS origins are an explicit list, with no wildcard and no credentials.

---

## 11. Hardware and Software Requirements

### 11.1 Minimum development and demonstration host (as verified)

| Resource | Requirement |
|---|---|
| CPU | 64-bit x86. Verified on 12 logical CPUs |
| Memory | **TBD.** Not measured. Four runtimes are involved (JVM, Python with XGBoost, PostgreSQL and the Keycloak JVM) |
| Disk | **TBD.** The synthetic pilot dataset and model artefacts are a few MB; Docker images are additional |
| Software | Docker Desktop, JDK 25, Maven, Python 3.13, Node.js (for Vite 8), a modern browser |

### 11.2 Client requirements

A current Chromium, Firefox, Edge or Safari browser with JavaScript enabled. The layout is responsive, and the
sidebar becomes a drawer on tablet widths (tested). No plug-ins are needed.

---

## 12. Functional Requirements Overview

The FRS defines **90 functional requirements (FR-001 to FR-090)** in eight groups. This table summarises them.
The FRS is authoritative for detail and acceptance criteria.

| Group | FR range | Count | Implemented | Partial | Not implemented |
|---|---|---|---|---|---|
| AUTH — Authentication & access control | FR-001 – FR-012 | 12 | 12 | 0 | 0 |
| DOM-01 — Parcel Registry | FR-013 – FR-024 | 12 | 9 | 0 | 3 |
| DOM-02 — Agricultural Indicator Engine | FR-025 – FR-036 | 12 | 10 | 2 | 0 |
| DOM-03 — Risk Scoring & Assessment | FR-037 – FR-054 | 18 | 16 | 2 | 0 |
| DOM-04 — Explainability & Fairness | FR-055 – FR-065 | 11 | 8 | 1 | 2 |
| DOM-05 — Officer Decision Desk | FR-066 – FR-076 | 11 | 10 | 0 | 1 |
| DOM-06 — Portfolio Risk Dashboard | FR-077 – FR-082 | 6 | 3 | 0 | 3 |
| ADM — Audit, administration & platform | FR-083 – FR-090 | 8 | 7 | 0 | 1 |
| **Total** | | **90** | **75** | **5** | **10** |

### 12.1 Mapping of the brief's key requirements

| Brief ID | The solution must | Done when | FRS requirements | Result |
|---|---|---|---|---|
| UC29-FR-001 | Locate parcel by ID or map | Parcel found ≤ 2 s | FR-018, FR-020, FR-022 | **By ID: met** (p95 36.6 ms, single workstation). **By map: not implemented** |
| UC29-FR-002 | Compute crop history, vigour, irrigation, drought risk, market access | Indicators for ≥ 95% of pilot parcels | FR-025 – FR-035 | **Partially verified**: 300 of 300 randomly sampled pilot parcels produced a complete model input (100%). The full 5 000-parcel run is not recorded |
| UC29-FR-003 | Compute risk score | AUC ≥ 0.75 on synthetic holdout | FR-037 – FR-053 | **Met**: 10-split mean test AUC 0.800 (fixed-seed split 0.751, validation 0.823) |
| UC29-FR-004 | Provide top contributing reasons | Reasons for 100% of scores | FR-055 – FR-058 | **Met** (enforced in engine, Core API parser and UI) |
| UC29-FR-005 | Record officer decision and override reason | Overrides require reason | FR-066 – FR-071 | **Met** (API, database CHECK and UI) |

---

## 13. Non-Functional Requirements

Measured values come from `docs/09-integration/05_performance_report.md`. They were taken on a single workstation
with a small database (5 parcels, 24 assessments). **They are not load-test or production SLA figures.**

### 13.1 Performance

| ID | Requirement | Source | Measured / verified | Status |
|---|---|---|---|---|
| NFR-PERF-01 | Parcel lookup by ID shall complete in ≤ 2 s | Brief UC29-FR-001 | p50 25.8 ms, p95 36.6 ms, max 38.0 ms (n = 30) | Met (single host) |
| NFR-PERF-02 | An assessment through the Core API should complete well within the engine read timeout (30 s) | Configuration | p50 67.0 ms, p95 105.8 ms (n = 10); first call after start 240 ms | Met (single host) |
| NFR-PERF-03 | Assessment list and detail reads should be interactive (< 1 s) | Usability | List p95 40.6 ms; detail p95 48.6 ms | Met (single host) |
| NFR-PERF-04 | Engine connect and read timeouts shall be bounded | Resilience | 2 s connect / 30 s read (`KSHETRAPAL_ENGINE_*`); browser timeout 45 s | Implemented |
| NFR-PERF-05 | List endpoints shall be paginated | Scalability | Default 20, maximum 100 (`kshetrapal.api.*`) | Implemented |
| NFR-PERF-06 | Every list filter shall be index-backed | Scalability | Indexes in V1/V2; `EXPLAIN ANALYZE` < 0.2 ms at demo size | Implemented |
| NFR-PERF-07 | Desk review time ≤ 10 min per application | Brief §06 | Not measured | TBD |
| NFR-PERF-08 | Initial web bundle should be minimised | Usability | 432.7 kB JS (134.8 kB gzip) with route-level splitting | Implemented |

### 13.2 Security

| ID | Requirement | Verified by | Status |
|---|---|---|---|
| NFR-SEC-01 | Every business endpoint shall require a valid Keycloak access token | `AuthorizationMatrixTest.everyBusinessEndpointNeedsAToken` | Implemented |
| NFR-SEC-02 | Tokens shall be RS256-signed by the realm and pass `iss`, `aud=kshetrapal-backend`, `exp`, `nbf` and `sub` checks; `alg=none` and HMAC confusion are rejected | `TokenValidationTest` (20 cases) | Implemented |
| NFR-SEC-03 | Authorization shall be enforced on the server for every request (URL rules plus `@PreAuthorize`). A forbidden role gets 403 before body validation | `AuthorizationMatrixTest.matrixIsEnforced`, `forbiddenRoleGets403EvenForAnInvalidBody` | Implemented |
| NFR-SEC-04 | No passwords or keys in source code. Configuration comes from environment variables, and startup fails without required values | `application.yml` (no defaults for DB or issuer), realm import uses `${ENV}` | Implemented |
| NFR-SEC-05 | The web application shall hold tokens in memory only | `auth.test.tsx` "never writes tokens to web storage" | Implemented |
| NFR-SEC-06 | Errors shall not reveal stack traces, SQL, hostnames or exception text | `AssessmentControllerTest.unexpectedErrorIs500WithoutStackTrace`, `engineUnavailableIs503WithoutInternals` | Implemented |
| NFR-SEC-07 | Per-user rate limiting shall bound abuse: 300 requests and 30 writes per minute per subject, then 429 with `Retry-After` | `UserRateLimitFilterTest`, `RateLimitIT` | Implemented (single-instance, in memory) |
| NFR-SEC-08 | Responses shall set `X-Frame-Options: DENY` and `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` | `SecurityConfig` | Implemented (Core API only; the web host has no CSP) |
| NFR-SEC-09 | The runtime database account should have least privilege, without DELETE, TRUNCATE or DDL on the audit table | `LeastPrivilegeRoleIT` | Implemented as a script. **The live local database still uses the owner account** |
| NFR-SEC-10 | Logs shall not contain loan amounts, coordinates, WKT, parcel IDs, passwords or JWTs | `AssessmentApiIT.logsContainNoLoanAmountsCoordinatesOrParcelIds`, `test_logs_contain_no_sensitive_values` | Implemented |
| NFR-SEC-11 | Clean security scans (SonarQube, Trivy, dependency CVE scan) | Brief rule 7 | Not implemented |

### 13.3 Reliability

| ID | Requirement | Verified | Status |
|---|---|---|---|
| NFR-REL-01 | An engine outage shall create no assessment and return a controlled 503, 504 or 502 | `AssessmentApiIT.engineOutagesCreateNoAssessment`; live drill: 503 in 63 ms | Implemented |
| NFR-REL-02 | Retried assessment requests shall not create duplicates (Idempotency-Key) | Live: 8 concurrent same-key requests gave exactly 1 row | Implemented |
| NFR-REL-03 | Database unavailability shall fail fast (≤ 5 s) and recover without restarting the API | Hikari 5 s timeout. Recovery measured at 4–5.3 s | Implemented |
| NFR-REL-04 | Stored records shall survive application restarts | `AssessmentApiIT.storedHistorySurvivesAnApplicationRestart` | Implemented |
| NFR-REL-05 | Engine responses shall be validated before storage (score consistency, band, disclaimers, status/HTTP agreement) | `EngineResponseParserTest` (14 cases) | Implemented |
| NFR-REL-06 | A prediction shall never be returned without a valid explanation | `test_shap_failure_withholds_score`, `test_inconsistent_explanation_withholds_score` | Implemented |

### 13.4 Scalability

| ID | Requirement | Status |
|---|---|---|
| NFR-SCAL-01 | The Core API should be stateless (no HTTP session), so it can scale horizontally | Implemented (stateless JWT). Rate limits are per instance and would need a gateway when scaled |
| NFR-SCAL-02 | The engine should support batch assessment | Partial: engine `/assessment/farm/batch` (≤ 50 items) exists but is not exposed through the Core API |
| NFR-SCAL-03 | Capacity targets (concurrent users, throughput) | **TBD.** No load test performed. 8 concurrent assessments finished in 272 ms wall time on one engine worker |

### 13.5 Availability

| ID | Requirement | Status |
|---|---|---|
| NFR-AVL-01 | Health endpoints shall exist for orchestration probes | Implemented (`/actuator/health`, liveness and readiness; engine `/health`) |
| NFR-AVL-02 | Availability target (for example 99.5%), high availability and backups | **TBD / Not implemented.** Single-instance local deployment; no backup or restore procedure in the repository |

### 13.6 Maintainability

| ID | Requirement | Evidence | Status |
|---|---|---|---|
| NFR-MNT-01 | Schema changes shall be versioned migrations | Flyway V1, V2 | Implemented |
| NFR-MNT-02 | Automated tests shall cover every layer | 207 Java (incl. Testcontainers PostGIS and Keycloak), 298 Python, 91 frontend; all passing at the Phase 9 regression | Implemented |
| NFR-MNT-03 | Role rules shall have a single source of truth | `security/Roles.java`; the UI mirrors it in `lib/access.ts` (tested for equality) | Implemented |
| NFR-MNT-04 | Models shall be versioned with metadata, metrics, feature contract and integrity self-test | `models/<version>/` + `LATEST` | Implemented |
| NFR-MNT-05 | CI pipeline and static analysis | — | Not implemented |

### 13.7 Usability

| ID | Requirement | Status |
|---|---|---|
| NFR-USE-01 | Users shall see only the navigation their role permits, and a typed-in restricted URL is blocked | Implemented (`access.test.tsx`) |
| NFR-USE-02 | Risk output shall use decision-support wording and never approve or reject language | Implemented ("This is a risk estimate to support your judgement…") |
| NFR-USE-03 | Missing values shall display "Not available", never 0 | Implemented (`lib.test.ts`) |
| NFR-USE-04 | Form errors (including server 409, 422 and 403) shall be shown in place without losing input | Implemented (`decision.test.tsx`) |
| NFR-USE-05 | Localisation (i18n) into regional languages | Not implemented (English only) |
| NFR-USE-06 | Formal accessibility conformance (WCAG 2.1 AA) | **TBD.** ARIA labels are used, but no audit has been performed |

---

## 14. Data Requirements

### 14.1 Logical data model

```mermaid
erDiagram
    PARCELS ||--o{ LOAN_APPLICATIONS : "parcel_ref"
    PARCELS ||--o{ ASSESSMENTS : "parcel_ref"
    LOAN_APPLICATIONS ||--o{ ASSESSMENTS : "loan_application_ref"
    ASSESSMENTS ||--o| OFFICER_DECISIONS : "assessment_ref (unique)"
    LOAN_APPLICATIONS ||--o| OFFICER_DECISIONS : "loan_application_ref (unique)"
    PARCELS {
        bigint id PK
        varchar parcel_id UK
        geometry boundary "MultiPolygon 4326"
        geometry centroid "Point 4326"
        numeric geodesic_area_ha
        numeric recorded_area_ha
        varchar state_district_village
        varchar soil_type
    }
    LOAN_APPLICATIONS {
        uuid application_id UK
        numeric loan_amount_inr
        numeric scale_of_finance_inr_ha
        numeric loan_to_sof_ratio
        varchar financed_crop
        varchar financed_season
        varchar status
    }
    ASSESSMENTS {
        uuid assessment_id UK
        varchar status
        varchar error_code
        numeric risk_probability
        smallint risk_score
        varchar risk_band
        varchar model_version
        boolean uses_synthetic_data
        jsonb engine_response
        varchar idempotency_key UK
    }
    OFFICER_DECISIONS {
        uuid decision_id UK
        varchar decision
        boolean is_override
        varchar override_reason
        varchar comments
        varchar officer_id
        boolean officer_verified
        varchar officer_roles
    }
    AUDIT_EVENTS {
        uuid event_id UK
        varchar event_type
        varchar entity_type
        varchar entity_id
        varchar actor_id
        varchar actor_roles
        varchar outcome
        varchar request_id
        jsonb details
    }
```

### 14.2 Data requirements

| ID | Requirement | Enforcement |
|---|---|---|
| DR-01 | All geometries shall be stored in EPSG:4326 (longitude, latitude). Areas shall be geodesic, never computed from degrees | Column types `geometry(MultiPolygon,4326)`; `ST_Area(boundary::geography)` |
| DR-02 | Parcel boundaries shall be valid and non-empty | `ck_parcels_boundary_valid` plus JTS and PostGIS validation |
| DR-03 | `parcel_id` shall be unique, immutable and match `^[A-Za-z0-9._:-]+$` (≤ 64 characters) | Unique constraint and CHECK; no update endpoint |
| DR-04 | A risk probability, score and band shall exist **only** for `COMPLETED` assessments | `ck_assessments_score_only_when_completed` |
| DR-05 | A loan application shall have no approve or reject state | `ck_loan_applications_status` (ASSESSED, ASSESSMENT_INCOMPLETE, ASSESSMENT_FAILED, DECISION_RECORDED) |
| DR-06 | At most one officer decision per assessment and per loan application | Unique constraints `uq_officer_decisions_assessment`, `uq_officer_decisions_application` |
| DR-07 | An override shall carry a non-blank reason; comments shall be non-blank | `ck_officer_decisions_override`, `ck_officer_decisions_comments` |
| DR-08 | Audit events shall be append-only | Triggers reject UPDATE, DELETE and TRUNCATE |
| DR-09 | The complete engine response shall be retained unmodified | `assessments.engine_response JSONB NOT NULL` (JSON object) |
| DR-10 | Financed season format `KHARIF_yyyy` or `RABI_yyyy_yy`; loan-to-SoF ratio in (0, 5] | CHECK constraints |
| DR-11 | Synthetic data shall be labelled wherever it is used | `uses_synthetic_data`, provenance in the engine response, UI badges |
| DR-12 | Data retention and archival periods | **TBD.** No policy is defined |

### 14.3 Data sources

| Data | Source in this build | Real data? |
|---|---|---|
| Parcels, seasons, NDVI, crop vigour, weather, irrigation, market access, loan outcomes | Synthetic Phase 2 pilot: 5 000 parcels in 21 districts, seed-reproducible (`python -m app.datasets.synthetic`) | No |
| NDVI rasters | Optional local GeoTIFF catalog (`NDVI_RASTER_DIR`). Tested with generated rasters only | No real Sentinel-2 processed |
| Market and road layers | Optional GeoJSON (`MARKETS_GEOJSON`, `ROADS_GEOJSON`) | Not configured with real data |
| Outcome label | `target_high_risk`: synthetic loan ≥ 90 days past due or restructured within 12 months | Proxy label |

---

## 15. Privacy and Security Requirements

| ID | Requirement | Status |
|---|---|---|
| SR-01 | No live client or borrower data shall be used (brief rule 5) | Implemented: synthetic data only, and labelled as such |
| SR-02 | Personal data minimisation: Kshetrapal stores no farmer name, contact or identity number. Parcel attributes are location and agronomic only | Implemented (schema has no personal fields) |
| SR-03 | User identity shall come only from the validated token (`sub`), never from headers or bodies | Implemented (`TokenValidationTest.identityHeadersAreIgnored`; `officerId` mismatch → 403) |
| SR-04 | Every write and every authorization denial shall be audited with actor, roles, outcome and request ID | Implemented |
| SR-05 | Audit records shall not contain tokens, secrets or boundary WKT | Implemented (`SecurityAuditIT.auditTrailStoresNoTokensOrSecrets`) |
| SR-06 | Denied-access audit entries shall record the route template, not the raw path (no ID leakage) | Implemented |
| SR-07 | Keycloak realm: brute-force protection on; password policy `length(12) and notUsername and notEmail`; access token lifespan 300 s; SSO idle 1 800 s | Implemented (realm import) |
| SR-08 | Transport security (TLS) in production | **TBD.** Local development uses HTTP on loopback; listed in `docs/06-security/08_limitations_and_production_checklist.md` |
| SR-09 | The engine shall be reachable only from the Core API | Partial: loopback bind and no CORS. No service-to-service authentication (mTLS planned) |
| SR-10 | Secrets management (Vault) | Not implemented (environment variables and `.env` files outside version control) |

---

## 16. AI/ML Requirements

| ID | Requirement | Implementation | Status |
|---|---|---|---|
| AIR-01 | The model shall be a gradient-boosting classifier trained on synthetic or proxy labels | XGBoost (`binary:logistic`), selected over LightGBM on validation ROC-AUC (0.823 vs 0.822) | Implemented |
| AIR-02 | Training shall be reproducible from code | `python -m app.training`, seeded split (seed 2026), artefacts in `models/<version>/` | Implemented |
| AIR-03 | Evaluation shall use **district-held-out** data to estimate generalisation to unseen regions | 13 train / 4 validation / 4 test districts, disjoint | Implemented |
| AIR-04 | Leakage controls: no identifiers, outcomes or district proxies; every feature is available at the prediction point | 9 leakage checks, all PASS | Implemented |
| AIR-05 | Model input shall be exactly the 59-feature contract, in order | `scoring/feature_contract.py`; mismatch → score withheld (`FEATURE_SCHEMA_MISMATCH`) | Implemented |
| AIR-06 | The prediction point shall be respected: only season `RABI_2023_24` can be scored, and outcome-season data are rejected | `PREDICTION_POINT_MISMATCH`; Core API passes the 422 through | Implemented |
| AIR-07 | Missing inputs shall not be imputed or substituted at inference | `INSUFFICIENT_INDICATOR_DATA` → `PARTIALLY_AVAILABLE`, no score | Implemented |
| AIR-08 | Score = round(100 × p); bands Low < 0.15 ≤ Medium < 0.30 ≤ High, configurable (`RISK_BAND_*`) | `scoring/risk_bands.py` | Implemented |
| AIR-09 | Model AUC ≥ 0.75 on the synthetic holdout (brief) | **Headline: 10-split mean test ROC-AUC 0.800** (σ 0.037). Fixed-seed test ROC-AUC 0.751, PR-AUC 0.464. Validation ROC-AUC 0.823. | **Met** |
| AIR-10 | Model metadata (version, metrics, features, warning) shall be available to authorised roles | `GET /api/v1/model-info` | Implemented |
| AIR-11 | Model drift monitoring and retraining APIs | — | Not implemented |

**Statement on the AUC result.** A single district-held-out split is a noisy estimator (σ ≈ 0.04 across seeds) because only four of 21 districts land in test. The headline KPI is therefore the **mean test ROC-AUC across 10 district splits = 0.800**, which clears the ≥ 0.75 target. The fixed-seed split (0.751) is reported as a secondary point estimate, also at or above target. The achievable ceiling on this synthetic data (generator's own observable-feature AUC) is 0.78 on the fixed test split and ~0.81 on validation, so the model is within ~0.03 of ceiling. Nothing is tuned on the test set; the hyper-parameter search runs district-grouped CV on training districts only, and model selection uses validation districts only. The model, the district split
and the data were not tuned on test districts. See
`docs/03-data-and-ml/model_evaluation_report.md` for the full metric table, the per-split sensitivity analysis and
the generator-ceiling diagnostic.

---

## 17. Explainability and Fairness Requirements

| ID | Requirement | Status |
|---|---|---|
| XFR-01 | Every completed score shall carry per-feature SHAP contributions (exact TreeSHAP, log-odds) | Implemented |
| XFR-02 | Explanations shall be additive: \|base + ΣSHAP − logit(p)\| within tolerance, otherwise the score is withheld | Implemented. Live check: deviation 0.000016 |
| XFR-03 | Top contributors shall be split into risk-increasing and protective by the **sign** of the SHAP value (top 5, \|contribution\| ≥ 0.01) | Implemented (engine and UI) |
| XFR-04 | Reason codes shall come from a controlled vocabulary (e.g. `DRT01`, `IRR02`, `MKT01`, `TMP02`) and be emitted only when the feature value supports the wording relative to the training-district median | Implemented |
| XFR-05 | 100% of scores shall have reasons (brief) | Implemented: the Core API parser rejects a completed response without an explanation |
| XFR-06 | Wording shall describe association with the estimate, not causation | Implemented (reason texts are comparative) |
| XFR-07 | Fairness metrics shall be computed across groups: selection rate, FPR, FNR, precision, recall and ROC-AUC per landholding-size band, with the four-fifths heuristic and minimum-sample rules | Implemented offline (`models/<version>/evaluation/fairness_report.md`, `fairness_summary` in model metadata) |
| XFR-08 | The fairness report shall be visible to risk analysts in the application | **Not implemented**: not exposed by `/model-info` or the UI |
| XFR-09 | No sensitive attribute shall be inferred. Landholding size is an analysis grouping and not a model feature | Implemented (`farm_area_ha`, `loan_amount_inr` excluded from features) |
| XFR-10 | What-if (counterfactual) analysis | Not implemented |

**Fairness findings (test districts, informational).** The selection-rate ratio is 0.47 between the Marginal
(< 1 ha) and Large (≥ 10 ha) bands, and the FNR differs by 0.25 between Medium and Small. Prevalence also differs
by group, the test set covers four districts, and the Large group has only 33 parcels. On all held-out districts
(n = 1 890) the selection-rate ratio is 0.73. These flags are disclosed, not resolved.

---

## 18. Acceptance Criteria (System Level)

| ID | Criterion | Evidence | Result |
|---|---|---|---|
| AC-01 | All automated suites pass | Java 207/207, Python 298/298, frontend 91/91, typecheck clean, production build succeeds | Pass (Phase 9 regression) |
| AC-02 | End-to-end live verification across all four roles, including outage drills | `tools/phase9/live_verify.py --outage`: 116/116 | Pass |
| AC-03 | A Loan Officer can register a parcel, assess it, view the score and reasons, and record a decision | Live UI walkthrough, 13 screenshots | Pass |
| AC-04 | An override without a reason is refused (422) | API, DB and UI tests | Pass |
| AC-05 | No score is shown for partial or failed assessments | Engine, DB constraint, parser and UI tests | Pass |
| AC-06 | Parcel lookup ≤ 2 s | p95 36.6 ms | Pass (single host) |
| AC-07 | Indicators for ≥ 95% of pilot parcels | 300/300 sample | Partial (sample) |
| AC-08 | AUC ≥ 0.75 on synthetic holdout | 10-split mean 0.800; fixed-seed 0.751 | **Pass** |
| AC-09 | Reasons for 100% of scores | Enforced and tested | Pass |
| AC-10 | Portfolio map available to the Risk Analyst (demo step 5) | — | **Fail** (not implemented) |
| AC-11 | Solution deployed on the hackathon server by the deadline | — | **TBD** |

---

## 19. Risks and Limitations

| # | Risk / limitation | Impact | Mitigation in build | Open action |
|---|---|---|---|---|
| R1 | Synthetic data and proxy labels only | Scores do not establish real creditworthiness | Labelled everywhere; disclaimers mandatory | Pilot with real, consented data |
| R2 | Single-split AUC is a noisy estimator (σ ≈ 0.04 over district seeds) | Interpretation volatility across seeds | Headline KPI promoted to 10-split mean (0.800 ≥ 0.75); fixed-seed value reported alongside | Unchanged — real outcomes are still needed for external validity |
| R3 | Only one financed season scorable (`RABI_2023_24`) | Limited coverage | Other seasons refused with a reason | Retrain per season |
| R4 | No portfolio or parcel map | Demo step 5 not met; no spatial insight | Aggregates on the dashboard | Map viewer (GeoServer or client map) |
| R5 | Fairness disparities flagged | Potential unequal error rates | Report produced and disclosed | Show in UI; mitigation study |
| R6 | Engine has no service authentication | Lateral risk inside the network | Loopback bind, no CORS | mTLS or private network |
| R7 | The live DB uses the owner account | Weaker defence in depth | Least-privilege script provided and tested | Activate `kshetrapal_runtime` |
| R8 | No deployment artefacts, CI or scans | Brief rules 3 and 7 at risk | Local stack documented | Dockerfiles, pipeline, Trivy/Sonar |
| R9 | No maker-checker or branch scoping; Admin can record decisions | Segregation of duties | All decisions audited with roles | Workflow and approval module |
| R10 | Rate limits are per instance | Ineffective when scaled out | — | Gateway limits |
| R11 | Performance measured on small data on one host | Capacity unknown | — | Load test |

---

## 20. Glossary

| Term | Definition |
|---|---|
| Assessment | One run of indicators → prediction → explanation for a parcel and loan terms. Status `COMPLETED`, `PARTIALLY_AVAILABLE` or `FAILED` |
| Decision support | Information that informs a human decision without making it |
| District-held-out | Evaluation on districts not used for training |
| ECE | Expected calibration error |
| Geodesic area | Area computed on the WGS 84 spheroid (PostGIS `geography`) |
| Idempotency-Key | Client-supplied key that makes a retried POST return the original result |
| Kharif / Rabi | Monsoon (Jun–Oct) and winter (Nov–Apr) cropping seasons in India |
| NDVI | Normalised Difference Vegetation Index, (NIR − Red) / (NIR + Red) |
| Override | An officer decision that contradicts the assessment: APPROVE on High, REJECT on Low, or APPROVE/REJECT without a score |
| PKCE | Proof Key for Code Exchange (OAuth 2.0 public-client protection) |
| Reason code | Controlled, human-readable explanation code derived from a SHAP contribution (e.g. `DRT01` drought exposure) |
| SHAP | SHapley Additive exPlanations: per-feature additive contributions to a prediction |
| SoF | Scale of finance: the recommended credit per hectare for a crop |
| Vigour | Crop vigour index derived from seasonal NDVI relative to the crop's expected profile |
| WKT | Well-Known Text geometry encoding |

## 21. References

1. *Kshetrapal UC29 — Explainable Farm Credit & Risk Intelligence*, problem statement (repository root PDF).
2. IEEE/ISO/IEC 29148:2018, *Systems and software engineering — Life cycle processes — Requirements engineering*.
3. RFC 9457, *Problem Details for HTTP APIs*.
4. RFC 7636, *Proof Key for Code Exchange*.
5. Lundberg & Lee (2017), *A Unified Approach to Interpreting Model Predictions* (SHAP).
6. Project documents: `docs/03-data-and-ml/*`, `docs/05-backend/*`, `docs/06-security/*`, `docs/07-frontend/*`,
   `docs/09-integration/*`.
7. Companion documents: `FRS_Document.md`, `Requirements_Traceability_Matrix.md` (this folder).
