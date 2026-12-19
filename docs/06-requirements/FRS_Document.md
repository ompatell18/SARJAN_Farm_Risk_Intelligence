# Functional Requirements Specification (FRS)

## Explainable Farm Credit & Risk Intelligence — Kshetrapal, Use Case 29

| Field | Value |
|---|---|
| Document ID | Kshetrapal-UC29-FRS |
| Version | 1.0 |
| Status | Issued for jury review |
| Date | 17 December 2026 |
| Parent document | `SRS_Document.md` (scope, architecture, non-functional, data, AI/ML and security requirements) |
| Traceability | `Requirements_Traceability_Matrix.md` |

---

## 1. Document Control

### 1.1 Revision history

| Version | Date | Description |
|---|---|---|
| 0.1 | 17-Dec-2026 | Requirements extracted from source code, schema and tests |
| 1.0 | 17-Dec-2026 | First issue, reconciled with the Phase 9 build |

### 1.2 Purpose and scope of this FRS

This FRS describes **how each functional module behaves**: its actors, inputs, processing, outputs, workflows,
validation, business rules and errors, and its acceptance criteria. It covers the six use-case modules from the
brief (DOM-01 to DOM-06) and two cross-cutting groups: authentication and access control (AUTH), and audit,
administration and platform behaviour (ADM).

System context, technology, non-functional requirements and data governance are in the SRS and are not
repeated here.

### 1.3 Conventions

* **FR-nnn** is a unique functional requirement. The brief's own IDs are cited as `UC29-FR-00n`.
* **Status**: `Implemented` (code plus automated test or live evidence), `Partial` (stated gap) or
  `Not implemented`.
* **Verified by** names real test methods. Java tests are `Class.method`, Python tests are
  `test_file.py::test_name` and frontend tests are `file › "test title"`.
* Core API endpoints are under `/api/v1`. Engine endpoints are marked *(engine)*. The engine is internal: only the
  Core API calls it.
* All errors from the Core API are `application/problem+json` with `status`, `title`, `detail`, a stable `code`,
  the `requestId` and, for validation, an `errors[]` list.

### 1.4 Module map

| Module ID | Name | FR range | Count |
|---|---|---|---|
| AUTH | Authentication & Role-Based Access Control | FR-001 – FR-012 | 12 |
| DOM-01 | Parcel Registry | FR-013 – FR-024 | 12 |
| DOM-02 | Agricultural Indicator Engine | FR-025 – FR-036 | 12 |
| DOM-03 | Risk Scoring Model & Assessment | FR-037 – FR-054 | 18 |
| DOM-04 | Explainability & Fairness | FR-055 – FR-065 | 11 |
| DOM-05 | Officer Decision Desk | FR-066 – FR-076 | 11 |
| DOM-06 | Portfolio Risk Dashboard | FR-077 – FR-082 | 6 |
| ADM | Audit Logging, Administration & Platform Behaviour | FR-083 – FR-090 | 8 |
| | **Total** | | **90** |

### 1.5 Functional module interaction

```mermaid
flowchart LR
    AUTH[AUTH<br/>Keycloak login · /me · roles]
    D1[DOM-01<br/>Parcel Registry]
    D2[DOM-02<br/>Indicator Engine]
    D3[DOM-03<br/>Risk Scoring & Assessment]
    D4[DOM-04<br/>Explainability & Fairness]
    D5[DOM-05<br/>Officer Decision Desk]
    D6[DOM-06<br/>Portfolio Dashboard]
    ADM[ADM<br/>Audit · errors · request IDs]
    AUTH --> D1 & D3 & D5 & D6 & ADM
    D1 -->|registered boundary + soil + area| D3
    D3 -->|parcel + loan terms| D2
    D2 -->|59-feature model input + provenance| D3
    D3 -->|probability, score, band| D4
    D4 -->|SHAP contributors + reason codes| D3
    D3 -->|stored assessment| D5
    D3 -->|assessment totals by status/band| D6
    D5 -->|decision & override totals| D6
    D1 & D3 & D5 -->|audit events| ADM
```

### 1.6 Data flow (assessment)

```mermaid
flowchart TB
    A[Officer input:<br/>parcelId + loanTerms] --> B{Parcel registered?}
    B -- no --> E1[404 PARCEL_NOT_FOUND<br/>engine not called]
    B -- yes --> C[Core API builds engine request:<br/>boundary WKT, EPSG 4326, recorded area,<br/>soil type, loan terms, store_result=false]
    C --> D[Engine: geometry checks & geodesic area]
    D --> F[Indicator groups: vegetation/NDVI, weather & drought,<br/>irrigation, market & road access + provenance]
    F --> G{59 features present,<br/>valid, compatible,<br/>prediction point OK?}
    G -- no --> P[status partially_available<br/>error code, no score]
    G -- yes --> H[XGBoost probability → score, band]
    H --> I[SHAP TreeExplainer + additivity check<br/>→ contributors + reason codes]
    I -- check fails --> P
    I -- ok --> K[status completed]
    D -- invalid geometry / unknown parcel --> FL[status failed]
    K & P & FL --> V[Core API validates response<br/>EngineResponseParser]
    V --> W[(One transaction: loan_application,<br/>assessment JSONB, audit ASSESSMENT_CREATED)]
    W --> X[201 AssessmentResponse]
```

---

## 2. Actors and Permission Matrix

| Capability / endpoint | LOAN_OFFICER | CREDIT_MANAGER | RISK_ANALYST | ADMIN |
|---|:-:|:-:|:-:|:-:|
| `GET /me` (any valid token, even without a Kshetrapal role) | ✔ | ✔ | ✔ | ✔ |
| `POST /parcels` — register parcel | ✔ | ✖ | ✖ | ✔ |
| `GET /parcels/{parcelId}` — view parcel | ✔ | ✔ | ✔ | ✔ |
| `POST /assessments` — create assessment | ✔ | ✖ | ✖ | ✔ |
| `GET /assessments`, `GET /assessments/{id}` | ✔ | ✔ | ✔ | ✔ |
| `POST /assessments/{id}/decision` — record decision | ✔ | ✖ | ✖ | ✔ |
| `GET /decisions` — review decisions | ✖ | ✔ | ✖ | ✔ |
| `GET /model-info` | ✖ | ✔ | ✔ | ✔ |
| `GET /audit-events` | ✖ | ✖ | ✖ | ✔ |
| UI: Indicators & explanations workspace (`/analysis`) | ✖ | ✖ | ✔ | ✔ |
| UI: Parcel management (`/parcels`) | ✖ | ✖ | ✖ | ✔ |

Source of truth: `services/core-api/.../security/Roles.java` and `SecurityConfig.java`. The UI mirror is in
`frontend/src/lib/access.ts`.

---

## 3. Module AUTH — Authentication & Role-Based Access Control

| Item | Description |
|---|---|
| **Module ID / name** | AUTH — Authentication & Role-Based Access Control |
| **Purpose** | Make sure only signed-in users with a Kshetrapal role can use the system, and that each role can do only what it is entitled to |
| **Description** | Keycloak (realm `kshetrapal`) authenticates users. The web app uses the public client `kshetrapal-web` with Authorization Code + PKCE (S256). The Core API is an OAuth 2.0 resource server that validates RS256 access tokens issued for audience `kshetrapal-backend`. Roles come from `realm_access.roles`. Only `ADMIN`, `LOAN_OFFICER`, `CREDIT_MANAGER` and `RISK_ANALYST` are recognised |
| **Actors** | All users; Keycloak (identity provider) |
| **Preconditions** | The user account exists in Keycloak with an e-mail address and one or more Kshetrapal realm roles (created by a Keycloak administrator) |
| **Inputs** | Username and password (entered on the Keycloak login page only); `Authorization: Bearer <JWT>` on API calls |
| **Processing** | Token signature check against the realm JWKS (cached) → claim checks (`exp`, `nbf` with 30 s skew, exact `iss`, `aud` contains `kshetrapal-backend`, non-blank `sub`) → role mapping → per-user rate limit → URL rule → `@PreAuthorize` method rule |
| **Outputs** | Authenticated principal (`sub`); `GET /me` → `{subject, username, roles[], tokenExpiresAt}`; 401 or 403 problem responses |
| **UI screens** | Keycloak login page; "Signing in" screen; identity-service-down screen with retry; session-expired screen; sidebar navigation per role |

**Main workflow**

1. The user opens the web app. `AuthGate` starts `keycloak-js` with PKCE and redirects to Keycloak.
2. The user signs in on Keycloak. The app receives the tokens and keeps them **in memory only**.
3. The app calls `GET /api/v1/me` and builds the navigation from the returned `roles`.
4. Each API call carries the bearer token. The Core API validates it and applies the role rules.

**Alternative workflows**

* A1 — Access token expired. On 401 the API client refreshes the token once and retries. If it still gets 401
  or the refresh fails, the session-expired screen is shown.
* A2 — The user has a valid token but no Kshetrapal role. `/me` succeeds, no navigation is shown, and every other
  endpoint returns 403.
* A3 — The user types a restricted URL. The route guard blocks the screen before its code chunk is downloaded.
  If the API is reached anyway, it returns 403.

**Exception handling**

| Condition | Response |
|---|---|
| No token, malformed token, other schemes (Basic, query parameter) | 401 `UNAUTHENTICATED` / `INVALID_TOKEN` with a `WWW-Authenticate: Bearer` challenge |
| Expired or not-yet-valid token, wrong issuer, wrong audience, missing `sub`, untrusted key, `alg=none`, HMAC confusion, tampered payload | 401 |
| Role not permitted | 403 `ACCESS_DENIED` (audited as `ACCESS_DENIED`, route template only) |
| Over 300 requests or 30 writes per minute for one subject | 429 `RATE_LIMITED` with `Retry-After` (no audit row, no processing) |
| Keycloak unreachable at app start | Error screen with retry |

**Validation and business rules**

* BR-AUTH-1 — Identity is taken **only** from the validated token. `X-User-Id`-style headers and body fields are
  ignored for identity.
* BR-AUTH-2 — Keycloak's own roles (`offline_access`, `default-roles-*`, client roles) grant nothing.
* BR-AUTH-3 — URL rules run before request-body validation, so a forbidden role always receives 403 and never a
  400 that would reveal validation rules.
* BR-AUTH-4 — The session is stateless: no HTTP session, no cookies, CSRF not applicable.

**Functional requirements**

| ID | Requirement | Status | Verified by |
|---|---|---|---|
| FR-001 | The system shall authenticate users through Keycloak using OIDC Authorization Code with PKCE (S256) via the public client `kshetrapal-web` | Implemented | `KeycloakIT.keycloakTokensAreAcceptedAndIdentityIsTheSubject`; `auth.test.tsx › "shows a signing-in screen until Keycloak init resolves"` |
| FR-002 | The web app shall keep tokens in memory and never write them to web storage | Implemented | `auth.test.tsx › "never writes tokens to web storage"` |
| FR-003 | The Core API shall accept only RS256 tokens signed by the realm with valid `exp`, `nbf`, `iss`, `aud=kshetrapal-backend` and `sub` | Implemented | `TokenValidationTest` (20 tests, e.g. `wrongOrMissingAudienceIsRejected`, `hmacAlgorithmConfusionIsRejected`) |
| FR-004 | The system shall map only the four Kshetrapal realm roles to authorities, with the principal name equal to the token subject | Implemented | `KeycloakRoleConverterTest.mapsOnlyKshetrapalRealmRoles`, `principalNameIsTheSubjectNotTheUsername` |
| FR-005 | `GET /api/v1/me` shall return the caller's subject, username, roles and token expiry, and the UI shall take roles only from it | Implemented | `auth.test.tsx › "takes roles only from GET /api/v1/me"`; `AuthorizationMatrixTest.aValidTokenWithoutRolesReachesNothingButMe` |
| FR-006 | The system shall enforce the role matrix (section 2) on the server for every endpoint, returning 403 before body validation | Implemented | `AuthorizationMatrixTest.matrixIsEnforced`, `forbiddenRoleGets403EvenForAnInvalidBody` |
| FR-007 | The system shall ignore identity headers and refuse non-bearer token locations | Implemented | `TokenValidationTest.identityHeadersAreIgnored`, `otherSchemesAndTokenLocationsAreNotAccepted` |
| FR-008 | The web app shall show each role only its permitted navigation and block restricted routes | Implemented | `lib.test.ts › "shows each role only its own navigation"`, `"mirrors the backend matrix"`; `access.test.tsx › "a token without a Kshetrapal role sees no navigation"` |
| FR-009 | On 401 the client shall refresh the token once and retry. If that fails, it shall show the session-expired screen | Implemented | `client.test.ts › "refreshes once after a 401 and retries with the new token"`; `auth.test.tsx › "treats a 401 that survives a refresh as an expired session"` |
| FR-010 | The user shall be able to sign out through Keycloak | Implemented | `auth.test.tsx › "signs out through Keycloak"` |
| FR-011 | The system shall limit each user to 300 requests and 30 writes per minute (configurable), answering 429 with `Retry-After` | Implemented | `UserRateLimitFilterTest.writesAreLimitedPerUserAndWindow`; `RateLimitIT.writesOverTheLimitGet429AndAreNotProcessed` |
| FR-012 | Health endpoints shall be public and reveal no details. Unknown paths shall be denied | Implemented | `SecurityAuditIT.healthIsPublicAndRevealsNothing`; `TokenValidationTest.healthAndUnknownPathsWithoutTokenAreNotExposed` |

**Acceptance criteria**

* AC-AUTH-1 — A request without a token to any business endpoint returns 401. With a forged token it returns 401.
* AC-AUTH-2 — For each of the 10 business endpoints × 4 roles, the response is 403 exactly where section 2 shows ✖.
* AC-AUTH-3 — After sign-in, `sessionStorage` and `localStorage` contain no token.
* AC-AUTH-4 — The 31st write in one minute by the same user returns 429 and creates no record.

**Relevant APIs**: `GET /api/v1/me`; Keycloak `/realms/kshetrapal/protocol/openid-connect/*`.
**Database entities**: none (identity is not stored except as `actor_id`, `officer_id` and roles on records).

---

## 4. Module DOM-01 — Parcel Registry

| Item | Description |
|---|---|
| **Module ID / name** | DOM-01 — Parcel Registry |
| **Purpose** | Hold the authoritative, validated boundary of each farm parcel so that indicators are computed on the right land |
| **Description** | Parcels are registered with an identifier and a WKT boundary in EPSG:4326. The boundary is validated twice: structurally by JTS in Java, and by PostGIS (GEOS). The geodesic area and centroid are computed by PostGIS. Parcels are immutable once registered |
| **Actors / permissions** | Register: LOAN_OFFICER, ADMIN. View: all roles |
| **Preconditions** | The user is authenticated with a permitted role. The parcel ID is not already registered (for registration) |
| **Inputs** | `parcelId` (required, ≤ 64, `^[A-Za-z0-9._:-]+$`); `boundaryWkt` (required, POLYGON/MULTIPOLYGON, lon lat order, ≤ 200 000 characters); `recordedAreaHa` (optional, > 0, ≤ 10 000, 4 dp); `stateName`, `districtName`, `villageName` (optional, ≤ 100, letters, digits and `.,'()-`); `soilType` (optional: `ALLUVIAL`, `BLACK_COTTON`, `RED_LATERITE`, `ARID_SANDY`) |
| **Processing** | Bean validation → duplicate check → JTS parse and checks → Polygon normalised to MultiPolygon (SRID 4326) → PostGIS validity, geodesic area and centroid → area plausibility (0.01–100 ha) → insert → audit `PARCEL_REGISTERED` |
| **Outputs** | 201 `ParcelResponse` `{parcelId, crs:"EPSG:4326", boundaryWkt, centroid{lon,lat}, geodesicAreaHa, recordedAreaHa, location{stateName,districtName,villageName}, soilType, createdAt, updatedAt}` with a `Location` header |
| **UI screens** | Register parcel (`/parcels/new`), Parcel management (`/parcels`, Admin), Parcel detail (`/parcels/:parcelId`), parcel lookup step of the New assessment wizard |

**Main workflow — register a parcel**

1. The officer opens *Register parcel* and enters the parcel ID, pastes the boundary WKT and fills in the
   optional attributes.
2. The UI pre-checks the WKT: the ring is closed, there are enough points, values are numeric and in range. It
   warns if latitude and longitude look swapped. It never modifies or repairs the geometry.
3. The UI sends `POST /api/v1/parcels`. The Core API validates, measures and stores the parcel.
4. The UI shows the stored record, including the server-computed geodesic area and centroid.

**Main workflow — find a parcel**

1. The user enters a parcel ID (lookup field), or picks one from recent assessments in the wizard.
2. The UI calls `GET /api/v1/parcels/{parcelId}` and shows the record or "not found".

**Alternative workflows**

* A1 — In the New assessment wizard, an unregistered parcel blocks the user from continuing and prompts
  registration first.
* A2 — The Admin uses *Parcel management* to look up a parcel or to go to registration.

**Exception handling**

| Condition | Response |
|---|---|
| Missing or ill-formed fields | 400 `VALIDATION_FAILED` with `errors[]` |
| Parcel ID already registered | 409 `PARCEL_ALREADY_EXISTS` (no overwrite) |
| Malformed WKT; not POLYGON/MULTIPOLYGON; empty; 3D coordinates; non-finite or out-of-range coordinates; > 10 000 vertices; self-intersection or other topology error (with location); span > 1°; PostGIS disagreement; area outside 0.01–100 ha | 422 `INVALID_GEOMETRY` with one explanatory message; nothing stored |
| Parcel not found | 404 `PARCEL_NOT_FOUND` |
| Path ID with illegal characters | 400 `VALIDATION_FAILED` |

**Business rules**

* BR-PAR-1 — Invalid geometry is rejected, never repaired.
* BR-PAR-2 — Areas are geodesic (`ST_Area(boundary::geography)/10000`), never computed in degrees.
* BR-PAR-3 — Parcel IDs are immutable. There is no update or delete endpoint, because assessments reference
  the boundary as assessed.
* BR-PAR-4 — The recorded area is kept as supplied. It is used by the engine for the loan-per-hectare ratio of
  provider-known parcels (FR-030).

**Functional requirements**

| ID | Requirement | Status | Verified by |
|---|---|---|---|
| FR-013 | The system shall register a parcel with ID, WKT boundary and optional recorded area, location names and soil type | Implemented | `ParcelApiIT.registerStoresValidatedGeometryWithGeodesicAreaAndAudit`; `ParcelControllerTest.registerReturns201` |
| FR-014 | The system shall enforce a unique, well-formed parcel ID and reject duplicates with 409 | Implemented | `ParcelApiIT.duplicateParcelIdIsConflict`; `SchemaConstraintsIT.invalidGeometryAndDuplicateParcelIdsAreRejected` |
| FR-015 | The system shall validate boundary structure: type, emptiness, 2D, coordinate ranges, vertex and length limits, topology and span | Implemented | `GeometryValidatorTest.invalidGeometryIsRejected`, `tooManyVerticesIsRejected`, `blankAndOverlongWktAreRejected` |
| FR-016 | The system shall confirm validity with PostGIS, compute the geodesic area and reject areas outside 0.01–100 ha | Implemented | `ParcelApiIT.invalidAndImplausibleGeometryIsNotStored`; `GeometryValidatorTest.areaOutsidePlausibleRangeIsRejected` |
| FR-017 | The system shall store boundaries as MultiPolygon in EPSG:4326 with a centroid, normalising POLYGON input | Implemented | `GeometryValidatorTest.polygonIsNormalisedToMultiPolygonInEpsg4326`, `multiPolygonIsAccepted` |
| FR-018 | The system shall return a parcel by ID to any Kshetrapal role, or 404 if unknown (brief: ≤ 2 s) | Implemented | `ParcelControllerTest.getValidatesPathAndReturns404`; `ParcelApiIT.unknownParcelIs404`; live p95 36.6 ms |
| FR-019 | The web app shall pre-validate WKT locally (closed ring, numbers, ranges, swapped-axis warning) without altering it | Implemented | `lib.test.ts › "rejects an unclosed ring without repairing it"`, `"warns about swapped latitude/longitude but does not change anything"` |
| FR-020 | The web app shall provide parcel registration, lookup by ID and a parcel detail screen | Implemented | `screens.test.tsx › "validates locally, sends the boundary unchanged and shows the stored parcel"`, `"shows geometry errors returned by the API"` |
| FR-021 | Every successful parcel registration shall be audited as `PARCEL_REGISTERED` | Implemented | `ParcelApiIT.registerStoresValidatedGeometryWithGeodesicAreaAndAudit` |
| FR-022 | The system shall allow locating a parcel on a map and display its boundary (UC29-FR-001 "by map") | **Not implemented** | — |
| FR-023 | The system shall list and search parcels by attributes (district, village, soil) with pagination | **Not implemented** (no `GET /api/v1/parcels` list) | — |
| FR-024 | The system shall allow correction or retirement of a parcel record | **Not implemented** (by design, parcels are immutable) | — |

**Acceptance criteria**

* AC-PAR-1 — Registering synthetic parcel `SYN-PB-LDH-000011` with its pilot WKT returns 201, a geodesic area
  > 0 and an audit row.
* AC-PAR-2 — Registering the same ID again returns 409, and the stored boundary is unchanged.
* AC-PAR-3 — A self-intersecting "bow-tie" polygon returns 422 `INVALID_GEOMETRY` and nothing is stored.
* AC-PAR-4 — `GET /parcels/{id}` for a registered parcel returns in under 2 s.

**API endpoints**: `POST /api/v1/parcels`, `GET /api/v1/parcels/{parcelId}`; *(engine)*
`POST /api/v1/indicators/geometry/validate`.
**Database entities**: `parcels`, `audit_events`.

---

## 5. Module DOM-02 — Agricultural Indicator Engine

| Item | Description |
|---|---|
| **Module ID / name** | DOM-02 — Agricultural Indicator Engine (Python, `app/indicators`) |
| **Purpose** | Turn the parcel and its data into objective, provenance-labelled agronomic indicators that form the model input |
| **Description** | Six indicator groups are computed over the **five history seasons** before the prediction point (Kharif 2021, Rabi 2021-22, Kharif 2022, Rabi 2022-23, Kharif 2023): crop vegetation health, seasonal NDVI, irrigation, rainfall & drought, temperature & heat stress, and market & road access. Values come from pluggable providers: the synthetic Phase 2 records provider (active in this build), a local NDVI GeoTIFF catalog provider, and GeoJSON market and road layers |
| **Actors** | System (called by DOM-03 through the Core API). Indicators are viewed by all roles on the assessment detail, and by the Risk Analyst in `/analysis` |
| **Preconditions** | The parcel is known to a provider **or** a boundary is supplied. The model's feature contract is loaded |
| **Inputs** | `parcel_id`, `boundary_wkt`, `crs_epsg`, `declared_area_ha`, `soil_type`, loan terms; optionally supplied NDVI, weather, irrigation and market data with a declared method |
| **Processing** | See table below |
| **Outputs** | `agricultural_indicators` (six groups with values, per-season detail, messages and status), `data_provenance` (source per group, synthetic, real-declared and unverified flags, imputed values, insufficient coverage), `model_input` (`status` ready/unavailable/invalid + 59 features) |
| **UI screens** | Assessment detail → *Agricultural indicators* and *Data sources & provenance* sections; Analysis workspace |

**Indicator processing**

| Group | Indicators produced (model features) | Method |
|---|---|---|
| Seasonal NDVI | `ndvi_mean_5s`, `ndvi_min_5s`, `ndvi_max_5s`, `ndvi_seasonal_std_5s`, `ndvi_intra_season_std_mean`, `ndvi_trend_slope` | Per-season aggregation of acquisitions; OLS trend over seasons. Raster path: zonal statistics with `rasterio`, a season is usable only with ≥ 60% valid parcel pixels and ≥ 3 valid acquisitions |
| Crop vegetation health | `vigour_mean_5s`, `vigour_min_5s`, `vigour_std_5s`, `vigour_trend_slope`, `poor_vigour_seasons`, `cropped_seasons`, `fallow_seasons`, `crop_diversity_count`, primary crop | Crop vigour relative to the expected crop profile; fallow seasons have no vigour |
| Irrigation | `irrigation_available`, `irrigation_reliability`, `irrigated_area_fraction`, `water_availability_index`, irrigation type | Record validation and consistency checks |
| Rainfall & drought | `rainfall_dev_mean_pct`, `rainfall_dev_std_pct`, `rainfall_dev_min_pct`, `drought_index_mean`, `drought_index_max`, `drought_exposure_seasons`, `severe_drought_seasons` | Seasonal deviation from normal; drought index and levels |
| Temperature & heat stress | `tmax_mean_c`, `tmax_anomaly_std_c`, `heat_stress_days_mean` | Seasonal statistics, heat-stress day counts |
| Market & road access | `distance_to_market_km`, `distance_to_paved_road_km`, `road_access_index`, `market_access_index`, road type | Geodesic distances from vector layers or records; access indices |
| Loan & soil | `loan_to_sof_ratio`, `loan_amount_per_ha`, soil type | From loan terms and the parcel area basis |

**Main workflow**

1. Validate the geometry (CRS transform, UTM zone, geodesic area and perimeter; warn on declared-area mismatch).
2. For each group, choose the source: supplied data, raster or vector layer, or synthetic records. Never fall
   back from a real source to synthetic values.
3. Compute indicators and per-season detail. Mark any group without sufficient data as `insufficient_data`.
4. Assemble the 59-feature model input in contract order with one-hot categories. Status is `ready` only if
   every feature is present and valid.
5. Attach provenance to every group.

**Alternative workflows**

* A1 — Parcel unknown to any provider but with a boundary supplied: the geometry is computed, other groups are
  `insufficient_data`, and the model input is `unavailable`. DOM-03 stores the assessment as
  `PARTIALLY_AVAILABLE` / `INSUFFICIENT_INDICATOR_DATA`.
* A2 — NDVI raster configured but coverage is insufficient: the season is unavailable and **no synthetic
  substitution** takes place.
* A3 — Supplied market distance measured as a straight line, or without a declared method: rejected for road
  distance. DOM-03 returns `INCOMPATIBLE_FEATURE_SOURCE` with no score.

**Exception handling**

| Condition | Engine outcome |
|---|---|
| Unknown parcel and no boundary | `failed` / `PARCEL_NOT_FOUND` (HTTP 404) |
| Invalid geometry, unknown CRS, projected coordinates declared as WGS 84 | `failed` / `INVALID_GEOMETRY` (422) |
| Inconsistent supplied irrigation, weather or market data | `failed` / `INVALID_INDICATOR_INPUT` (422) |
| Data provider unreadable | `failed` / `PROVIDER_ERROR` (503) |
| Outcome-season (Rabi 2023-24) data supplied as history | Rejected (prediction-point protection) |

**Business rules**

* BR-IND-1 — Missing values are reported as missing, never imputed by the engine. Values that the *source*
  already imputed are flagged.
* BR-IND-2 — Synthetic values are labelled `synthetic` and are never described as satellite observations.
* BR-IND-3 — Supplied (caller-provided) data are labelled *unverified*, neither synthetic nor real.
* BR-IND-4 — Provider-known parcels use the recorded `farm_area_ha` for `loan_amount_per_ha`, as in training.
  Supplied boundaries use the geodesic area.
* BR-IND-5 — Only the five history seasons are accepted. Duplicate, unknown or outcome seasons are rejected.

**Functional requirements**

| ID | Requirement | Status | Verified by |
|---|---|---|---|
| FR-025 | The engine shall compute NDVI and crop-vigour history indicators over the five history seasons, including trends, fallow count and crop diversity | Implemented | `test_indicator_calculations.py::test_history_aggregation_formulas`, `::test_all_fallow_has_no_vigour`, `::test_ols_slope_edge_cases` |
| FR-026 | The engine shall derive seasonal NDVI from a local GeoTIFF catalog with pixel-coverage (≥ 0.6) and acquisition (≥ 3) rules | **Partial**: implemented and tested on generated rasters; no real Sentinel-2 data processed | `test_indicator_calculations.py::test_raster_catalog_end_to_end`, `::test_nodata_and_coverage`, `::test_insufficient_acquisitions` |
| FR-027 | The engine shall compute rainfall-deviation, drought-index and temperature/heat-stress indicators | Implemented | `test_indicator_calculations.py::test_rainfall_deviation`, `::test_drought_index_and_levels`, `::test_heat_stress_days` |
| FR-028 | The engine shall compute irrigation availability, reliability, irrigated fraction and water-availability index, rejecting inconsistent records | Implemented | `test_indicator_calculations.py::test_valid_record`, `::test_invalid_records`; `test_indicator_engine.py::test_inconsistent_irrigation_rejected` |
| FR-029 | The engine shall compute geodesic market and paved-road distances and access indices, never using straight-line distance as road distance | Implemented | `test_indicator_calculations.py::test_geodesic_distance`, `::test_indices`; `test_assessment.py::test_vector_layer_straight_line_never_used_as_road_distance` |
| FR-030 | The engine shall validate geometry, transform CRS and compute geodesic area, warning on declared-area mismatch | Implemented | `test_indicator_geometry.py::test_area_not_from_degrees`, `::test_declared_area_mismatch_warns`, `::test_swapped_lat_lon_hint` |
| FR-031 | Every indicator group shall carry provenance, and a real source shall never fall back to synthetic values | Implemented | `test_assessment.py::test_every_group_has_provenance`, `::test_synthetic_ndvi_never_called_satellite`; `test_indicator_engine.py::test_missing_raster_coverage_never_falls_back_to_synthetic` |
| FR-032 | The engine shall not impute missing inputs and shall flag source-imputed values | Implemented | `test_indicator_calculations.py::test_missing_rainfall_not_imputed`; `test_assessment.py::test_imputed_values_flagged` |
| FR-033 | The engine shall assemble exactly the 59-feature model input in contract order, with no identifiers or outcomes | Implemented | `test_indicator_engine.py::test_feature_names_types_and_no_identifiers`; `test_assessment.py::test_feature_order_and_count`, `::test_no_identifier_or_outcome_inputs` |
| FR-034 | The engine shall expose internal indicator endpoints (calculate, get by parcel, geometry validate, health) | Implemented (internal; not exposed through the Core API) | `test_indicator_api.py::test_fully_supplied`, `::test_stored_then_provider`, `::test_validate_valid`, `::test_health` |
| FR-035 | Indicators shall be produced for ≥ 95% of pilot parcels (UC29-FR-002) | **Partial**: 300/300 random sample produced `ready` model inputs reproducing training features; a full 5 000-parcel run is not recorded | `test_indicator_engine.py::test_synthetic_parcels_reproduce_training_features` |
| FR-036 | The UI shall display the indicator groups and show missing values as "Not available" (never 0) | Implemented | `lib.test.ts › "keeps missing indicator values as null"`; `assessment.test.tsx › "renders all eight sections and splits factors by SHAP direction"` |

**Acceptance criteria**

* AC-IND-1 — For a pilot parcel, all six groups are `ok`, the model input is `ready` with 59 features, and the
  values match the training row (|Δ| ≤ 2e-4).
* AC-IND-2 — For a parcel with no data, the model input is `unavailable`, and the assessment carries no score
  and no synthetic substitute.
* AC-IND-3 — Every group in a response names its source, and synthetic groups say `synthetic`.

**API endpoints** *(engine, internal)*: `POST /api/v1/indicators/calculate`, `GET /api/v1/indicators/{parcel_id}`,
`POST /api/v1/indicators/geometry/validate`, `GET /api/v1/indicators/health`. Through the Core API, indicators are
delivered inside `AssessmentResponse.result`.
**Database entities**: `assessments.engine_response` (JSONB) stores the indicators as assessed.

---

## 6. Module DOM-03 — Risk Scoring Model & Assessment

| Item | Description |
|---|---|
| **Module ID / name** | DOM-03 — Risk Scoring Model & Assessment |
| **Purpose** | Produce a calibrated probability, a 0–100 score and a Low/Medium/High band for a loan application on a parcel, or withhold the score with a reason, and keep a durable, reproducible record |
| **Description** | The engine (`app/scoring`, `app/assessment`) runs indicators → model-input checks → XGBoost prediction → SHAP explanation in one call (`POST /api/v1/assessment/farm`). The Core API (`AssessmentService`) orchestrates the call, validates the response, and stores the loan application, the assessment (with the full engine JSON) and an audit event. Model `3.0.0-xgboost-f101f302` (59 features) is selected through the `LATEST` pointer |
| **Actors / permissions** | Create: LOAN_OFFICER, ADMIN. View and list: all roles |
| **Preconditions** | The parcel is registered (DOM-01). The engine is reachable with its model loaded |
| **Inputs** | `parcelId`; **exactly one of** `loanTerms` (new application) or `applicationId` (re-assessment of an undecided application on the same parcel). `loanTerms`: `loanAmountInr` (required, > 0, ≤ 1e9), `loanToSofRatio` (> 0, ≤ 5) and/or `scaleOfFinanceInrHa` (> 0, ≤ 1e6), `financedCrop` (RICE, WHEAT, COTTON, SOYBEAN, MAIZE, GROUNDNUT, PIGEON_PEA, PEARL_MILLET, SORGHUM, MUSTARD, CHICKPEA), `financedSeason` (default `RABI_2023_24`). Optional header `Idempotency-Key` (8–128 characters) |
| **Processing** | Idempotency replay check → load parcel and terms (short TX) → engine call **outside** any TX → parse and validate the engine response → one TX: create/update loan application, insert assessment, audit `ASSESSMENT_CREATED` |
| **Outputs** | 201 (new) or 200 (idempotent replay) `AssessmentResponse` `{assessmentId, applicationId, parcelId, status, errorCode, risk{probability, score, band, modelVersion} or null, usesSyntheticData, decisionSupportOnly:true, notice, disclaimers, officerDecision, createdAt, result}` |
| **UI screens** | New assessment wizard (`/assessments/new`, 5 steps), Assessment history (`/assessments`), Assessment detail (`/assessments/:id`, 8 sections) |

**Scoring logic**

| Step | Rule |
|---|---|
| Probability | `p` = XGBoost `predict_proba` (binary:logistic) on the 59-feature vector |
| Score | `round(100 × p)` (0–100) |
| Band | Low: p < 0.15 · Medium: 0.15 ≤ p < 0.30 · High: p ≥ 0.30 (`RISK_BAND_MEDIUM_MIN`, `RISK_BAND_HIGH_MIN`). These are decision-support thresholds, not lending policy |
| Classification threshold (evaluation only) | 0.18 (F1-optimal on training out-of-fold predictions) |

**Assessment status model**

```mermaid
stateDiagram-v2
    [*] --> Requested
    Requested --> COMPLETED: indicators ready, prediction & explanation valid
    Requested --> PARTIALLY_AVAILABLE: indicators returned, score withheld
    Requested --> FAILED: invalid geometry / unknown parcel / bad input
    Requested --> NotCreated: engine unavailable, timeout, 5xx, invalid response, rejected request
    COMPLETED --> Decided: officer decision recorded
    PARTIALLY_AVAILABLE --> Decided: officer decision recorded
    FAILED --> [*]: cannot carry a decision
    NotCreated --> [*]: nothing stored (audit ASSESSMENT_ENGINE_FAILURE)
```

Loan application status follows the assessment: `COMPLETED → ASSESSED`, `PARTIALLY_AVAILABLE →
ASSESSMENT_INCOMPLETE`, `FAILED → ASSESSMENT_FAILED`, and after a decision `DECISION_RECORDED`.

**Withheld-score error codes** (`PARTIALLY_AVAILABLE`): `INSUFFICIENT_INDICATOR_DATA`, `INVALID_MODEL_INPUT`,
`INCOMPATIBLE_FEATURE_SOURCE`, `FEATURE_SCHEMA_MISMATCH`, `PREDICTION_POINT_MISMATCH`, `MODEL_UNAVAILABLE`,
`EXPLANATION_FAILED`, `PREDICTION_FAILED`. **Failed** codes: `INVALID_REQUEST`, `PARCEL_NOT_FOUND`,
`INVALID_GEOMETRY`, `INVALID_INDICATOR_INPUT`, `PROVIDER_ERROR`, `INTERNAL_ERROR`.

**Main workflow — New assessment wizard (Loan Officer)**

1. **Select parcel**: enter an ID or pick one from the 50 most recent assessments. `GET /parcels/{id}`.
2. **Loan terms**: amount, ratio and/or scale of finance, crop, season (default `RABI_2023_24`).
3. **Review**: parcel and terms side by side. Nothing has been sent yet.
4. **Submit**: `POST /assessments` with a fresh Idempotency-Key for this attempt.
5. **Result**: risk estimate (or the no-score explanation), SHAP factors, warnings, disclaimers, and links to the
   full details and to record a decision.

*Example (from the stored engine fixture for pilot parcel `SYN-PB-LDH-000001`)*: probability 0.059951 → score
**6** → band **Low**, model `3.0.0-xgboost-f101f302`. The top risk-increasing factor is *Temperature variability*
(`tmax_anomaly_std_c` = 1.1141, SHAP +0.284, reason `TMP02` "More variable seasonal temperatures than typical").

**Alternative workflows**

* A1 — **Re-assessment**: `{parcelId, applicationId}` reuses the stored terms of an undecided application.
* A2 — **Retry after outage**: the UI retries with the *same* Idempotency-Key, so at most one assessment is
  created.
* A3 — **Partial result**: stored and shown with "No risk score available" and the engine's reason (for example
  "36 required feature(s) could not be produced").
* A4 — **Unsupported season**: the engine rejects it, giving 422 `ENGINE_REJECTED_REQUEST` with field messages.
  Nothing is stored.

**Exception handling (Core API)**

| Condition | Response |
|---|---|
| Both or neither of `loanTerms` / `applicationId`; invalid terms | 400 `VALIDATION_FAILED` |
| Bad `Idempotency-Key` format | 400 `INVALID_IDEMPOTENCY_KEY` |
| Same key, different body | 409 `IDEMPOTENCY_KEY_REUSED` |
| Parcel not registered | 404 `PARCEL_NOT_FOUND` (engine not called) |
| Application unknown / on another parcel / already decided | 404 `APPLICATION_NOT_FOUND` / 409 `APPLICATION_PARCEL_MISMATCH` / 409 `DECISION_ALREADY_RECORDED` |
| Engine unreachable / timeout / 5xx / unusable response / validation rejection | 503 `ENGINE_UNAVAILABLE` / 504 `ENGINE_TIMEOUT` / 502 `ENGINE_ERROR` / 502 `ENGINE_INVALID_RESPONSE` / 422 `ENGINE_REJECTED_REQUEST`. **No assessment is stored**; audit `ASSESSMENT_ENGINE_FAILURE` |
| List: bad page or size, `from` ≥ `to`, bad filter values | 400 `INVALID_PAGINATION` / `INVALID_FILTER` / `VALIDATION_FAILED` |
| Unknown assessment | 404 `ASSESSMENT_NOT_FOUND` |

**Business rules**

* BR-RSK-1 — A score exists if and only if the status is `COMPLETED` (engine, Core API parser, DB CHECK and UI).
* BR-RSK-2 — The engine response is validated before storage: the score must equal round(100p), the band must
  match the thresholds, p must be in [0, 1], the explanation and model version must be present for COMPLETED,
  partial or failed responses must carry no score or explanation, disclaimers must be present, and the status
  must agree with the HTTP code.
* BR-RSK-3 — The engine is called with `store_result=false`. The Core API is the system of record.
* BR-RSK-4 — Only `RABI_2023_24` is scorable with the current model.
* BR-RSK-5 — Decided applications cannot be re-assessed.

**Functional requirements**

| ID | Requirement | Status | Verified by |
|---|---|---|---|
| FR-037 | The model shall be a gradient-boosting classifier trained reproducibly on synthetic data, with XGBoost and LightGBM compared and selected on validation ROC-AUC only | Implemented | `test_training_pipeline.py::test_both_models_trained_and_compared`, `::test_selection_uses_validation_only`, `::test_reproducible` |
| FR-038 | Training shall use a seeded, disjoint district split (train/validation/test) | Implemented | `test_training_pipeline.py::test_disjoint_and_complete`, `::test_trained_split_has_no_district_overlap` |
| FR-039 | Training shall run and pass leakage checks (no identifiers, outcomes or district proxies; prediction-point availability) | Implemented | `test_training_pipeline.py::test_all_pipeline_leakage_checks_passed`, `::test_district_constant_proxy_is_detected` |
| FR-040 | The engine shall return probability, score = round(100p) and the configurable Low/Medium/High band | Implemented | `test_explainability.py::test_band_assignment`, `::test_risk_score`, `::test_configured_bands_used_by_service` |
| FR-041 | The system shall withhold the score (status `PARTIALLY_AVAILABLE` with a reason code) when inputs are insufficient, invalid, incompatible or unexplainable | Implemented | `test_assessment.py::test_insufficient_indicators_for_new_parcel`, `::test_feature_schema_mismatch_withholds_score`, `::test_model_unavailable`; `AssessmentApiIT.partialAssessmentIsStoredWithoutAnyScore` |
| FR-042 | The engine shall enforce the prediction point: score only the supported financed season and reject outcome-season data | Implemented | `test_assessment.py::test_prediction_point`; `test_indicator_engine.py::test_outcome_season_rejected` |
| FR-043 | Model artefacts shall be versioned and integrity-checked at load (feature contract, self-test, corrupt file, path traversal, tampered dataset) | Implemented | `test_training_pipeline.py::test_artifact_files_and_metadata`, `::test_corrupt_model_file_is_incompatible`, `::test_path_traversal_version_rejected` |
| FR-044 | The model shall be loaded once per process and reused across requests | Implemented | `test_assessment.py::test_model_loaded_once_not_per_request` |
| FR-045 | The Core API shall create an assessment for a registered parcel with new loan terms or an existing application, storing the full engine response | Implemented | `AssessmentApiIT.completedAssessmentIsStoredWithFullEngineResponse`, `reassessmentUsesStoredTermsAndDecisionsAreRecordedOnce` |
| FR-046 | Assessment creation shall be idempotent by `Idempotency-Key` (replay 200; reused key with a different body 409) | Implemented | `AssessmentApiIT.idempotencyKeyPreventsDuplicates`; `AssessmentControllerTest.idempotentReplayReturns200`; `client.test.ts › "sends the Idempotency-Key and reports 201 vs 200 replay"` |
| FR-047 | Engine outages shall create no assessment, map to controlled 503/504/502/422 responses and be audited | Implemented | `AssessmentApiIT.engineOutagesCreateNoAssessment`; `AssessmentEngineClientTest.slowEngineTimesOut`, `unreachableEngineIsUnavailable` |
| FR-048 | The Core API shall validate every engine response before storage (BR-RSK-2) | Implemented | `EngineResponseParserTest.completedWithInconsistentScoreIsRejected`, `partialAssessmentCarryingAScoreIsRejected`, `statusAndHttpCodeMustAgree` |
| FR-049 | Loan terms shall be validated identically in the UI and the API | Implemented | `AssessmentControllerTest.invalidLoanTermsAreRejected`; `lib.test.ts › "validates loan terms like the API"` |
| FR-050 | The UI shall provide the five-step assessment wizard with outage retry using the same key | Implemented | `assessment.test.tsx › "runs the five steps and shows the scored result with the exact request contract"`, `"reports engine outages and lets the officer retry with the same idempotency key"` |
| FR-051 | Assessments shall be listable newest first with filters (parcelId, status, several statuses, riskBand, modelVersion, applicationId, from/to, hasDecision) and pagination (default 20, max 100) | Implemented | `AssessmentApiIT.listSupportsPaginationAndFilters`, `listFiltersByDecisionStatusAndSeveralStatuses`; `AssessmentControllerTest.listValidatesFilters` |
| FR-052 | The assessment detail shall present eight sections (overview, parcel & terms, indicators, risk, explanation, provenance, warnings, model) and never show a score for non-completed results | Implemented | `assessment.test.tsx › "renders all eight sections and splits factors by SHAP direction"`, `"never shows a score for partial results, even if risk were present"` |
| FR-053 | The model shall reach ROC-AUC ≥ 0.75 on the synthetic holdout (UC29-FR-003) | **Met**: headline is the 10-split mean test ROC-AUC = 0.800 (σ 0.037); fixed-seed split 0.751; validation 0.823 | `models/3.0.0-xgboost-313e2c47/metrics.json` |
| FR-054 | The system shall support batch assessment of several parcels | **Partial**: engine `POST /api/v1/assessment/farm/batch` (≤ 50 items) only; not exposed by the Core API or UI | `test_assessment.py::test_over_several_parcels`, `::test_mixed_results`, `::test_limits` |

**Acceptance criteria**

* AC-RSK-1 — Assessing a registered pilot parcel with valid terms returns 201 `COMPLETED`, with score =
  round(100p) and a band consistent with 0.15/0.30.
* AC-RSK-2 — A parcel without indicator data is stored as `PARTIALLY_AVAILABLE` / `INSUFFICIENT_INDICATOR_DATA`
  with `risk = null`.
* AC-RSK-3 — Eight concurrent requests with one Idempotency-Key produce one 201, seven 200 and one database row.
* AC-RSK-4 — With the engine stopped, the request returns 503 `ENGINE_UNAVAILABLE` quickly and no row is
  created.
* AC-RSK-5 — A database insert of a score on a non-completed assessment is rejected by `ck_assessments_score_only_when_completed`.

**API endpoints**: `POST /api/v1/assessments`, `GET /api/v1/assessments`, `GET /api/v1/assessments/{assessmentId}`;
*(engine)* `POST /api/v1/assessment/farm`, `POST /api/v1/assessment/farm/batch`, `GET /api/v1/assessment/{id}`,
`GET /api/v1/assessment/health`, `POST /api/v1/risk/predict`, `POST /api/v1/risk/predict/batch`,
`GET /api/v1/risk/health`.
**Database entities**: `loan_applications`, `assessments`, `audit_events`, `parcels`.

---

## 7. Module DOM-04 — Explainability & Fairness

| Item | Description |
|---|---|
| **Module ID / name** | DOM-04 — Explainability & Fairness |
| **Purpose** | Make every score understandable to the officer, and give analysts the evidence to judge whether the model treats groups consistently |
| **Description** | *Explainability* (runtime): `shap.TreeExplainer` computes exact TreeSHAP values in log-odds for each prediction. Contributions are checked for additivity, split by sign into risk-increasing and protective factors, and mapped to controlled reason codes. *Fairness* (offline, during training): `app/training/fairness.py` evaluates group metrics across synthetic landholding-size bands and writes `fairness_report.md/.json` plus `fairness_summary` in the model metadata. *Model transparency*: `GET /model-info` passes through version, features, metrics and the synthetic-data warning |
| **Actors / permissions** | Explanations: all roles (on assessment detail). Analysis workspace: RISK_ANALYST, ADMIN. Model information: RISK_ANALYST, CREDIT_MANAGER, ADMIN. Fairness report: repository artefact only |
| **Preconditions** | A completed prediction (for explanations); a trained model version (for fairness and model info) |
| **Inputs** | The 59-feature vector and the model; training-district medians (`reason_reference`); test predictions with landholding bands |
| **Outputs** | `explainability {top_risk_increasing_contributors[], top_protective_contributors[], reason_codes[], shap_values[], base_value_log_odds, method, note, consistency}`; fairness tables; model-info JSON |
| **UI screens** | Assessment detail → *Explanation & reason codes*, *Model information*; Analysis (`/analysis`) single and compare views; Model information (`/model`) |

**Reason-code families** (controlled vocabulary, `app/explainability/reason_codes.py`): `DRT` drought, `RAI`
rainfall, `TMP` temperature, `IRR` irrigation, `MKT` market and road, `VEG` NDVI vegetation, `CRP` crop vigour
and cropping history, `SOI` soil and `LON` loan terms (36 codes in total). A code is emitted only if (1) the SHAP contribution has the matching sign and
|contribution| ≥ 0.01, **and** (2) the feature value lies on the risk side (or protective side) of the
training-district median. At the most favourable observed value, absolute wording is used (for example "No
drought-exposure seasons in the history").

**Main workflow — explain a score**

1. Compute the SHAP values for the 59 features. Group one-hot categories back to their source feature
   (for example `soil_type`).
2. Check additivity: |base + ΣSHAP − logit(p)| within tolerance. If it fails, withhold the score
   (`EXPLANATION_FAILED`).
3. Select the top 5 risk-increasing (SHAP > 0) and top 5 protective (SHAP < 0) contributors with |SHAP| ≥ 0.01.
4. Map them to reason codes under the value-support rule.
5. The UI renders the factors in two columns **by SHAP sign** (it does not trust the direction label alone) and
   lists the reason texts.

**Main workflow — analyst comparison**

1. The Risk Analyst opens `/analysis` and filters completed assessments by band.
2. *Analyse* shows the risk estimate, SHAP explanation and indicators. *Compare* shows two assessments side by
   side with feature values and signed SHAP values, and warns if the model versions differ.

**Exception handling**

| Condition | Behaviour |
|---|---|
| SHAP computation error or additivity failure | No prediction is returned (engine 500 for `/risk/predict`; `PARTIALLY_AVAILABLE` / `EXPLANATION_FAILED` in an assessment) |
| Completed engine response without an explanation or model version | Rejected by the Core API parser (502 `ENGINE_INVALID_RESPONSE`) |
| Model info unavailable | 503 `ENGINE_UNAVAILABLE` / 504 `ENGINE_TIMEOUT` / 502 `MODEL_INFO_UNAVAILABLE`; the UI shows an outage message |
| Fairness group below 30 parcels, or a rate denominator below 10 | Reported but excluded from disparity comparisons; ROC-AUC needs ≥ 50 parcels and ≥ 10 per class |

**Business rules**

* BR-XAI-1 — No score without a valid explanation (UC29-FR-004: reasons for 100% of scores).
* BR-XAI-2 — Reason wording states association with the estimate, not causation.
* BR-XAI-3 — Landholding size is an analysis grouping, not a model feature or protected attribute. No
  sensitive attribute is inferred.
* BR-XAI-4 — Fairness flags (four-fifths heuristic, FPR/FNR gaps) are informational and disclosed, not
  automatically "fixed".

**Functional requirements**

| ID | Requirement | Status | Verified by |
|---|---|---|---|
| FR-055 | The engine shall compute exact TreeSHAP contributions per prediction and verify additivity, withholding the score on failure | Implemented | `test_explainability.py::test_additivity_and_native_agreement`, `::test_additivity_failure_raises`; `test_assessment.py::test_shap_failure_withholds_score` |
| FR-056 | The system shall present the top risk-increasing and protective contributors split by SHAP sign (top N = 5, \|SHAP\| ≥ 0.01) | Implemented | `test_explainability.py::test_top_n_respected`, `::test_small_contribution_ignored`; `lib.test.ts › "splits contributors strictly by SHAP sign"` |
| FR-057 | The system shall map contributions to controlled reason codes only when the feature value supports the wording | Implemented | `test_explainability.py::test_risk_reason_requires_risky_value`, `::test_protective_reason`, `::test_categorical_direction_enforced`, `::test_mapping_covers_all_features` |
| FR-058 | Every completed score shall carry supported reason codes (UC29-FR-004: 100%) | Implemented | `test_explainability.py::test_every_prediction_has_supported_reasons`; `EngineResponseParserTest.completedWithoutExplanationOrModelVersionIsRejected`; live: 9/9 reason codes matched SHAP sign |
| FR-059 | The training pipeline shall report global SHAP importance (mean \|SHAP\|) on test districts | Implemented (offline report) | `models/.../evaluation/evaluation_report.md`; `test_training_pipeline.py::test_artifact_files_and_metadata` |
| FR-060 | The training pipeline shall evaluate fairness across landholding-size bands (selection rate, FPR, FNR, precision, recall, ROC-AUC, four-fifths flag, minimum-sample rules) | **Partial**: implemented offline with in-house metrics (not Fairlearn); one grouping dimension only | `test_training_pipeline.py::test_report_structure`, `::test_small_groups_flagged_insufficient` |
| FR-061 | The fairness report shall be available to Risk Analysts in the application (API or UI) | **Not implemented** (`fairness_summary` is stored in model metadata but not returned by `/model-info`) | — |
| FR-062 | Authorised roles shall view model information (version, features, split, metrics, thresholds, synthetic warning) | Implemented | `SecurityAuditIT.modelInfoIsPassedThroughForAnalystsOnly`; `screens.test.tsx › "shows model metrics and the synthetic-data warning"`, `"reports model-info outages"` |
| FR-063 | The Risk Analyst shall be able to analyse one completed assessment and compare two side by side | Implemented | `screens.test.tsx › "analyses and compares two completed assessments"` |
| FR-064 | The system shall offer what-if (counterfactual) analysis of indicator or loan-term changes | **Not implemented** (brief: "if time permits") | — |
| FR-065 | Every prediction and assessment shall carry decision-support and synthetic-data disclaimers | Implemented | `test_assessment.py::test_disclaimers`; `EngineResponseParserTest.missingDisclaimersAreRejected`; `AssessmentControllerTest.createReturns201WithLocationAndDecisionSupportNotice` |

**Acceptance criteria**

* AC-XAI-1 — For a completed assessment, |base_value + ΣSHAP − logit(p)| ≤ tolerance. Live: 0.000016.
* AC-XAI-2 — Each reason code's feature has a SHAP value of the matching sign and magnitude ≥ 0.01.
* AC-XAI-3 — The UI shows positive-SHAP factors only under "increases risk" and negative only under
  "reduces risk".
* AC-XAI-4 — A Loan Officer never triggers a `/model-info` request (not permitted). An analyst sees test ROC-AUC
  0.703 and the synthetic warning.

**API endpoints**: `GET /api/v1/model-info`; explanation inside `GET /api/v1/assessments/{id}` (`result.explainability`);
*(engine)* `GET /api/v1/model/info`.
**Database entities**: `assessments.engine_response` (explanations as assessed), `assessments.model_version`.

---

## 8. Module DOM-05 — Officer Decision Desk

| Item | Description |
|---|---|
| **Module ID / name** | DOM-05 — Officer Decision Desk |
| **Purpose** | Capture the human credit decision against the assessment, with accountability, and flag and justify overrides |
| **Description** | The parcel risk card is the assessment detail view (DOM-03/04). From it, a Loan Officer records one of four decision types with mandatory comments. `DecisionService.isOverride` classifies the decision; an override needs a reason. The officer is the token subject. Credit Managers review decisions with filters |
| **Actors / permissions** | Record: LOAN_OFFICER, ADMIN. Review: CREDIT_MANAGER, ADMIN. View the decision on an assessment: all roles |
| **Preconditions** | The assessment exists, is `COMPLETED` or `PARTIALLY_AVAILABLE`, belongs to a loan application, and has no decision on it or its application |
| **Inputs** | `decision` ∈ {`APPROVE`, `REJECT`, `REFER_FOR_REVIEW`, `REQUEST_MORE_INFORMATION`} (required); `comments` (required, non-blank, ≤ 4 000); `overrideReason` (≤ 2 000; required for overrides); `officerId` (optional, deprecated; must equal the caller's `sub` or username) |
| **Processing** | Identity check → load assessment → decidability checks → override classification → reason check → insert decision (unique constraints) → set application `DECISION_RECORDED` → audit `OFFICER_DECISION_RECORDED` |
| **Outputs** | 201 `DecisionResponse` `{decisionId, assessmentId, decision, override, overrideReason, comments, officerId(sub), officerUsername, officerRoles[], officerVerified:true, decidedAt}` |
| **UI screens** | Record decision (`/assessments/:id/decision`), Pending decisions (`/decisions/pending`), Decision review (`/decisions`), Dashboard decision queue card |

**Override rule** (identical in `DecisionService.isOverride` and `frontend/src/lib/override.ts`)

| Assessment | APPROVE | REJECT | REFER_FOR_REVIEW / REQUEST_MORE_INFORMATION |
|---|---|---|---|
| COMPLETED · Low | normal | **override** | normal |
| COMPLETED · Medium | normal | normal | normal |
| COMPLETED · High | **override** | normal | normal |
| PARTIALLY_AVAILABLE (no score) | **override** | **override** | normal |
| FAILED | not allowed | not allowed | not allowed |

**Main workflow**

```mermaid
sequenceDiagram
    actor LO as Loan Officer
    participant UI as Decision page
    participant API as Core API
    participant DB as PostgreSQL
    LO->>UI: Open pending queue → select assessment
    UI->>API: GET /assessments?status=COMPLETED,PARTIALLY_AVAILABLE&hasDecision=false
    LO->>UI: Choose decision, enter comments
    UI->>UI: isOverride? → require override reason
    LO->>UI: Confirm summary
    UI->>API: POST /assessments/{id}/decision (no officerId)
    API->>API: officer = token sub, checks, isOverride
    API->>DB: INSERT officer_decisions, application → DECISION_RECORDED, audit
    API-->>UI: 201 DecisionResponse
    UI-->>LO: Stored decision (officer, roles, verified, time)
```

**Alternative workflows**

* A1 — A decision already exists: the page shows it read-only instead of the form.
* A2 — Credit Manager review: `GET /decisions` filtered by officer, decision type, override flag and date range.
  Paginated.
* A3 — Admin records a decision: permitted. The Admin role is recorded in `officer_roles`.

**Exception handling**

| Condition | Response |
|---|---|
| `officerId` differs from the caller | 403 `OFFICER_IDENTITY_MISMATCH` (audited `ACCESS_DENIED` with the claimed ID) |
| Assessment not found | 404 `ASSESSMENT_NOT_FOUND` |
| FAILED assessment or no loan application | 409 `ASSESSMENT_NOT_DECIDABLE` |
| Decision already recorded (including a concurrent race) | 409 `DECISION_ALREADY_RECORDED` |
| Override without a reason | 422 `OVERRIDE_REASON_REQUIRED` (message names the band or no-score case) |
| Missing decision or comments; over-length fields | 400 `VALIDATION_FAILED` |
| Role not permitted | 403 `ACCESS_DENIED` |

**Business rules**

* BR-DEC-1 — Kshetrapal never generates a decision. Decisions are recorded only from a human request.
* BR-DEC-2 — One decision per assessment **and** per loan application (DB unique constraints).
* BR-DEC-3 — Overrides require a non-blank reason (API, DB CHECK and UI).
* BR-DEC-4 — The officer identity is the token subject. `officerVerified=true` for all decisions made since
  authentication was introduced. Earlier rows remain `false`, unchanged.
* BR-DEC-5 — Once decided, the application cannot be re-assessed.

**Functional requirements**

| ID | Requirement | Status | Verified by |
|---|---|---|---|
| FR-066 | A Loan Officer or Admin shall record one of four decision types with mandatory comments on a decidable assessment | Implemented | `AssessmentControllerTest.decisionIsValidatedAndRecorded`; `decision.test.tsx › "validates, confirms and records without sending an officer ID"` |
| FR-067 | The system shall classify overrides by the rule above and require an override reason (422 otherwise) | Implemented | `DecisionRulesTest.overrideRules`; `SchemaConstraintsIT.overrideNeedsReasonAndAuditIsAppendOnly`; `decision.test.tsx › "requires an override reason for REJECT on a Low estimate"`, `"treats APPROVE on a partial assessment as an override"` |
| FR-068 | The decision shall be attributed to the authenticated token subject; a mismatched `officerId` shall be refused and audited | Implemented | `SecurityAuditIT.decisionIsAttributedToTheTokenSubjectAndSpoofingIsRefused`, `decisionWithoutOfficerIdUsesTheCallerAndAdminRoleIsRecorded` |
| FR-069 | At most one decision per assessment and per loan application (409 on repeat) | Implemented | `AssessmentApiIT.reassessmentUsesStoredTermsAndDecisionsAreRecordedOnce`; `decision.test.tsx › "handles a duplicate decision (409) without losing the form"` |
| FR-070 | FAILED assessments shall not accept decisions | Implemented | `AssessmentApiIT.failedAssessmentCannotCarryADecision`; `decision.test.tsx › "refuses decisions on failed assessments"` |
| FR-071 | Recording a decision shall set the application to `DECISION_RECORDED` and block re-assessment; no application state shall mean approval or rejection | Implemented | `DecisionRulesTest.applicationStatusNeverImpliesALoanDecision`; `SchemaConstraintsIT.loanApplicationsHaveNoApprovalStateAndValidTerms` |
| FR-072 | The officer shall have a queue of undecided, decidable assessments with an exact total | Implemented | `decision.test.tsx › "asks the API for undecided, decidable assessments and shows the exact total"` |
| FR-073 | The decision page shall show a confirmation summary before sending, show an existing decision read-only, and surface server errors in place | Implemented | `decision.test.tsx › "shows an existing decision instead of the form"`, `"shows the server override rule and authorization failures"` |
| FR-074 | Credit Managers and Admins shall review decisions filtered by officer, decision type, override flag and date range | Implemented | `SecurityAuditIT.creditManagersReviewDecisionsByOfficer` |
| FR-075 | Each decision shall be audited as `OFFICER_DECISION_RECORDED` with decision, override, band, actor roles and request ID | Implemented | `SecurityAuditIT.auditRecordsTheAuthenticatedActorRoleOutcomeAndRequestId` |
| FR-076 | Overrides should require a second-person (maker-checker) approval, with branch or ownership scoping | **Not implemented** | — |

**Acceptance criteria**

* AC-DEC-1 — APPROVE on a High assessment without `overrideReason` returns 422. With a reason, it returns 201
  and `override=true`.
* AC-DEC-2 — A second decision on the same assessment returns 409.
* AC-DEC-3 — The stored `officer_id` equals the token `sub`; `officer_roles` lists the caller's roles.
* AC-DEC-4 — Credit Managers see the decision in `GET /decisions?override=true`. Loan Officers get 403 on that
  endpoint.

**API endpoints**: `POST /api/v1/assessments/{assessmentId}/decision`, `GET /api/v1/decisions`,
`GET /api/v1/assessments?hasDecision=false&status=COMPLETED,PARTIALLY_AVAILABLE`.
**Database entities**: `officer_decisions`, `loan_applications`, `assessments`, `audit_events`.

---

## 9. Module DOM-06 — Portfolio Risk Dashboard

| Item | Description |
|---|---|
| **Module ID / name** | DOM-06 — Portfolio Risk Dashboard |
| **Purpose** | Give managers, analysts and administrators an aggregate view of assessed risk and decision activity |
| **Description** | The dashboard (`/`) is role-aware. It computes **exact totals** from the backend by issuing `size=1` list queries and reading `totalElements` (there is no separate summary endpoint). It shows assessment counts by status, the risk-band distribution of completed assessments, the 8 most recent assessments, and role-specific cards. Portfolio filtering is done in Assessment history. **There is no portfolio map and no geographic or exposure aggregation** |
| **Actors / permissions** | All roles see the summary. Decision cards: CREDIT_MANAGER, ADMIN. Queue card: LOAN_OFFICER. Audit card: ADMIN |
| **Preconditions** | Authenticated user with a Kshetrapal role |
| **Inputs** | Filters on `GET /assessments` (status, riskBand, modelVersion, from/to, hasDecision, parcelId, applicationId), `GET /decisions` (override) and `GET /audit-events` (outcome) |
| **Processing** | Parallel count queries (TanStack Query); band shares = count / (Low + Medium + High) |
| **Outputs** | Tiles: all, completed, partial and failed assessments; Low/Medium/High bar with percentages; awaiting-decision count; decisions and overrides; audit events and denied events; recent assessments table; quick actions per role |
| **UI screens** | Dashboard (`/`), Assessment history (`/assessments`) |

**Main workflow**

1. The user signs in and lands on the dashboard.
2. The tiles load the totals. The band bar shows the distribution of completed assessments.
3. The user follows a quick action or opens Assessment history to filter by band, status, date or decision state.

**Exception handling**: an API error on the totals shows an error state with retry. With no data, an empty state
is shown ("No assessments yet"). Counts are labelled as synthetic demonstration totals, **not portfolio exposure
figures**.

**Business rules**

* BR-PF-1 — Totals are exact backend counts, never samples from one page.
* BR-PF-2 — Cards are shown only to roles allowed to call the underlying endpoint, so no 403 is triggered.

**Functional requirements**

| ID | Requirement | Status | Verified by |
|---|---|---|---|
| FR-077 | The dashboard shall show exact assessment totals by status, the Low/Medium/High distribution and the 8 most recent assessments | Implemented | `dashboard.test.tsx › "shows backend totals, band distribution and recent assessments"`, `"shows an empty state with no assessments"` |
| FR-078 | The dashboard shall show role-specific cards (officer decision queue; manager decisions and overrides; admin audit events and denials) and quick actions | Implemented | `dashboard.test.tsx › "shows backend totals, band distribution and recent assessments"`; `decision.test.tsx › "asks the API for undecided, decidable assessments and shows the exact total"` |
| FR-079 | Users shall filter the assessment portfolio by status, band, model version, application, date range and decision state, with pagination | Implemented (via Assessment history and FR-051) | `AssessmentApiIT.listSupportsPaginationAndFilters`; `screens.test.tsx › "sends filters to the API and paginates"` |
| FR-080 | The Risk Analyst shall view a portfolio map of assessed parcels coloured by risk band (brief DOM-06, demo step 5) | **Not implemented** | — |
| FR-081 | The system shall aggregate risk and exposure by geography (state, district) and loan amount | **Not implemented** (no district filter or exposure endpoint) | — |
| FR-082 | Users should export portfolio reports (CSV or PDF) | **Not implemented** | — |

**Acceptance criteria**

* AC-PF-1 — With N stored assessments, "All assessments" displays N, and Low + Medium + High equals the number
  of COMPLETED assessments.
* AC-PF-2 — A Loan Officer's dashboard shows the queue card and no audit card.
* AC-PF-3 *(not met)* — A portfolio map renders assessed parcels by band.

**API endpoints**: `GET /api/v1/assessments` (with `size=1` for counts), `GET /api/v1/decisions`,
`GET /api/v1/audit-events`.
**Database entities**: `assessments`, `officer_decisions`, `audit_events` (read only).

---

## 10. Module ADM — Audit Logging, Administration & Platform Behaviour

| Item | Description |
|---|---|
| **Module ID / name** | ADM — Audit, administration and platform behaviour |
| **Purpose** | Provide an immutable record of who did what, give administrators oversight, and make every failure diagnosable without leaking internals |
| **Description** | `AuditService` writes `audit_events` rows in the same transaction as the business change. `ACCESS_DENIED` and engine failures are written in their own transaction. Database triggers make the table append-only. Admins read it through `GET /audit-events`. `RequestLoggingFilter` assigns or propagates `X-Request-Id`, which appears in logs, audit rows and error bodies |
| **Actors / permissions** | ADMIN (audit viewer, parcel management). User and role administration happens in the **Keycloak admin console**, outside Kshetrapal |
| **Inputs** | Audit filters: `eventType`, `actorId`, `entityType` (`^[A-Z_]{1,32}$`), `entityId`, `outcome` (`SUCCESS`/`FAILURE`/`DENIED`), `from`, `to`, `page`, `size` |
| **Outputs** | `AuditEventResponse {eventId, eventType, entityType, entityId, actorId, actorVerified, actorRoles[], outcome, requestId, details, occurredAt}`, paginated |
| **UI screens** | Audit events (`/audit`), Parcel management (`/parcels`), Dashboard admin card |

**Audited event types**

| Event | Entity | Outcome | Written when |
|---|---|---|---|
| `PARCEL_REGISTERED` | PARCEL | SUCCESS | Parcel stored |
| `ASSESSMENT_CREATED` | ASSESSMENT | SUCCESS | Assessment stored (any status), with band, model version and re-assessment flag |
| `ASSESSMENT_ENGINE_FAILURE` | PARCEL | FAILURE | Any engine call failure (unavailable, timeout, error, invalid response, rejected request); no assessment stored |
| `OFFICER_DECISION_RECORDED` | ASSESSMENT | SUCCESS | Decision stored, with decision, override and band |
| `ACCESS_DENIED` | ENDPOINT (route template) or ASSESSMENT | DENIED | Any 403 from an authenticated user (ENDPOINT); officer identity mismatch (ASSESSMENT) |

**Business rules**

* BR-AUD-1 — No API updates or deletes audit records. UPDATE, DELETE and TRUNCATE are blocked by triggers.
* BR-AUD-2 — Unauthenticated (401) and malformed requests write no audit rows, which prevents flooding.
  Rate-limited requests write none either.
* BR-AUD-3 — Audit details never contain tokens, secrets or boundary WKT.
* BR-AUD-4 — Legacy rows from before authentication (`actorId="unauthenticated"`, `actorVerified=false`) are
  shown exactly as stored.

**Functional requirements**

| ID | Requirement | Status | Verified by |
|---|---|---|---|
| FR-083 | The system shall write an audit event for every business write, engine failure and authorization denial, with actor `sub`, roles, outcome and request ID | Implemented | `SecurityAuditIT.auditRecordsTheAuthenticatedActorRoleOutcomeAndRequestId`; `IdentityMigrationIT.verifiedRowsMustCarryRolesAndOutcome` |
| FR-084 | Audit events shall be append-only at the database level, and the runtime role shall be unable to tamper with them | Implemented | `SchemaConstraintsIT.overrideNeedsReasonAndAuditIsAppendOnly`; `LeastPrivilegeRoleIT.runtimeRoleCannotTamperWithTheAuditTrail` |
| FR-085 | Admins shall view the audit trail with filters and pagination. Other roles shall get 403 | Implemented | `SecurityAuditIT.onlyAdminsReadTheAuditTrailAndLegacyRowsAreShownAsStored`; `screens.test.tsx › "distinguishes legacy unauthenticated events and offers no edit or delete"`, `"sends filters to the API and paginates"` |
| FR-086 | Audit rows and logs shall not contain tokens, secrets, WKT, coordinates or loan amounts | Implemented | `SecurityAuditIT.auditTrailStoresNoTokensOrSecrets`; `AssessmentApiIT.logsContainNoLoanAmountsCoordinatesOrParcelIds` |
| FR-087 | Access-denied audit entries shall record the route template, not raw path IDs. Unauthenticated requests shall write no rows | Implemented | `AuthorizationMatrixTest.deniedTargetIsTheRouteTemplateNotTheRawPath`, `deniedPathIdsAreNotRecorded`; `SecurityAuditIT.unauthenticatedAndInvalidRequestsWriteNoAuditRows` |
| FR-088 | Administrators should manage users and role assignments inside Kshetrapal | **Not implemented** (performed in the Keycloak admin console) | — |
| FR-089 | All errors shall be RFC 9457 problem documents with a stable `code` and `requestId`, without stack traces, SQL or hostnames. The UI shall parse them | Implemented | `AssessmentControllerTest.unexpectedErrorIs500WithoutStackTrace`, `malformedJsonAndWrongMediaTypeAreControlled`; `client.test.ts › "parses problem+json into ApiError with code, errors and requestId"` |
| FR-090 | Each request shall carry a correlation ID (`X-Request-Id`) propagated to logs, audit rows and error responses | Implemented | `SecurityAuditIT.auditRecordsTheAuthenticatedActorRoleOutcomeAndRequestId` |

**Acceptance criteria**

* AC-AUD-1 — After a parcel registration, an assessment and a decision, three SUCCESS events exist under the
  officer's `sub` with `LOAN_OFFICER`.
* AC-AUD-2 — `UPDATE audit_events …` raises "audit_events is append-only".
* AC-AUD-3 — Every 403 in the four-role matrix produces one `ACCESS_DENIED` row with the correct actor and
  request ID (live: 16/16).

**API endpoints**: `GET /api/v1/audit-events`; `GET /actuator/health`.
**Database entities**: `audit_events`.

---

## 11. Operations by Actor (Summary)

| Actor | Operations (FR references) |
|---|---|
| **Loan Officer** | Sign in (FR-001); register parcel (FR-013); look up parcel (FR-018, FR-020); create assessment via the wizard (FR-045, FR-050); view risk card, indicators and reasons (FR-036, FR-052, FR-056); work the pending queue (FR-072); record a decision or override (FR-066 – FR-068); view history (FR-051) |
| **Credit Manager** | Dashboard decision and override totals (FR-078); review decisions by officer, type, override or date (FR-074); view assessments and model information (FR-051, FR-062) |
| **Risk Analyst** | Analyse and compare assessments (FR-063); model information (FR-062); portfolio band distribution and filters (FR-077, FR-079). *Fairness report, portfolio map and what-if are not available in the app (FR-061, FR-080, FR-064)* |
| **Administrator** | All officer operations; parcel management (FR-020); audit viewer (FR-085); dashboard audit and denial totals (FR-078). *User and role management is in Keycloak (FR-088)* |

## 12. Requirement Status Summary

| Status | Count | FR IDs |
|---|---|---|
| Implemented | 75 | All not listed below |
| Partial | 5 | FR-026, FR-035, FR-053, FR-054, FR-060 |
| Not implemented | 10 | FR-022, FR-023, FR-024, FR-061, FR-064, FR-076, FR-080, FR-081, FR-082, FR-088 |
| **Total** | **90** | |
