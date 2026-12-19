# Kshetrapal – AI & Geospatial Engine

Explainable Farm Credit & Risk Intelligence  
**Use Case 29** | Python 3.13 · FastAPI · XGBoost · SHAP · Rasterio

---

## Service Purpose

This microservice provides AI-driven farm credit risk scoring and geospatial analytics to the Kshetrapal platform. It is consumed exclusively by the Java Spring Boot core-api over internal REST calls.

Capabilities (Phase 1 foundation; Phase 2+ for full implementation):

| Module | Responsibility |
|--------|---------------|
| `app/scoring/` | ML risk prediction (XGBoost / LightGBM) |
| `app/training/` | Model training pipeline and artefact management |
| `app/explainability/` | SHAP-based feature attribution and explanations |
| `app/indicators/` | Geospatial indicators – NDVI, drought, irrigation |
| `app/api/v1/` | Versioned REST endpoints |
| `app/core/` | Config, logging, exception handling |
| `app/schemas/` | Pydantic request / response models |

---

## Architecture

```
services/ai-geo-engine/
├── main.py                     # App factory + root/health endpoints
├── pytest.ini                  # Test configuration
├── requirements.txt
├── .env.example
├── .gitignore
│
├── app/
│   ├── core/
│   │   ├── config.py           # Env-based settings (python-dotenv)
│   │   ├── logging.py          # Centralised logging setup
│   │   └── exceptions.py       # Global exception handlers
│   │
│   ├── schemas/
│   │   ├── health.py           # Pydantic response models
│   │   ├── risk.py             # Phase 3: risk request/response models (validated parcel features)
│   │   ├── indicators.py       # Phase 4: indicator engine request/response models
│   │   └── assessment.py       # Phase 5: farm assessment request/response models
│   │
│   ├── api/
│   │   └── v1/
│   │       ├── health.py       # GET /api/v1/health
│   │       ├── risk.py         # Phase 3: /model/info, /risk/health, /risk/predict, /risk/predict/batch
│   │       ├── indicators.py   # Phase 4: /indicators/health, /geometry/validate, /calculate, /{parcel_id}
│   │       ├── assessment.py   # Phase 5: /assessment/health, /farm, /farm/batch, /{assessment_id}
│   │       └── router.py       # Aggregates all v1 routers
│   │
│   ├── datasets/synthetic/     # Phase 2: synthetic dataset generator, validation, dictionary, CLI
│   ├── scoring/                # Phase 3: feature contract, artifacts, risk bands, prediction service
│   ├── training/               # Phase 3: training CLI, district split, evaluation, fairness, reports
│   ├── explainability/         # Phase 3: SHAP explainer and controlled reason codes
│   ├── indicators/             # Phase 4: geometry, NDVI, weather/drought, irrigation, market, providers, engine
│   ├── assessment/             # Phase 5: integrated assessment service, compatibility checks, error codes
│   └── storage/                # Phase 5: ResultRepository interface + in-memory implementation
│
└── tests/
    ├── conftest.py             # Shared test fixtures
    ├── test_health.py          # Endpoint tests (Phase 1)
    ├── test_synthetic_dataset.py # Dataset generation/validation tests (Phase 2)
    ├── test_training_pipeline.py # Split, leakage, metrics, artifacts, fairness (Phase 3)
    ├── test_explainability.py  # SHAP, reason codes, risk bands (Phase 3)
    ├── test_risk_api.py        # Risk/model endpoints, batch, missing model (Phase 3)
    ├── indicator_fixtures.py   # Local test rasters / layers (Phase 4)
    ├── test_indicator_geometry.py     # Geometry validation, area, CRS (Phase 4)
    ├── test_indicator_calculations.py # NDVI rasters, weather, irrigation, market (Phase 4)
    ├── test_indicator_engine.py       # Provenance, no-fallback, model compatibility (Phase 4)
    ├── test_indicator_api.py          # /api/v1/indicators endpoints (Phase 4)
    └── test_assessment.py             # Integrated assessment, batch, storage, compatibility (Phase 5)
```

`models/` (trained artifacts) is created by training and is gitignored.

---

## Prerequisites

- Python 3.13
- pip (bundled with the `.venv` virtual environment)

---

## Environment Configuration

Copy the example file and edit as needed:

```bash
cp .env.example .env
```

| Variable | Default | Description |
|----------|---------|-------------|
| `APP_NAME` | `Kshetrapal AI & Geospatial Engine` | Service display name |
| `APP_VERSION` | `1.0.0` | Semantic version |
| `ENVIRONMENT` | `development` | `development` / `staging` / `production` |
| `HOST` | `127.0.0.1` | Bind address (loopback: the engine has no authentication; only the Core API may reach it) |
| `PORT` | `8000` | Listen port |
| `DEBUG` | `false` | Enables hot-reload when `true` |
| `LOG_LEVEL` | `INFO` | `DEBUG` / `INFO` / `WARNING` / `ERROR` |
| `API_DOCS_ENABLED` | `true` in development, else `false` | Serve `/docs`, `/redoc`, `/openapi.json` (the engine sends no CORS headers; browsers never call it) |

Never commit `.env` – it is git-ignored.

---

## Installation

```bash
# Windows (PowerShell)
cd services/ai-geo-engine
.venv\Scripts\pip install -r requirements.txt

# macOS / Linux
cd services/ai-geo-engine
.venv/bin/pip install -r requirements.txt
```

---

## Running Locally

```bash
# Windows (PowerShell)
.venv\Scripts\python main.py

# macOS / Linux
.venv/bin/python main.py
```

Or via uvicorn directly with hot-reload:

```bash
# Windows
.venv\Scripts\uvicorn main:app --reload --port 8000

# macOS / Linux
.venv/bin/uvicorn main:app --reload --port 8000
```

---

## API Endpoints (Phase 1)

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Service name, version, description, environment |
| `GET` | `/health` | Service health check |
| `GET` | `/api/v1/health` | Versioned health check |
| `GET` | `/docs` | Swagger UI (interactive) |
| `GET` | `/redoc` | ReDoc documentation |
| `GET` | `/openapi.json` | OpenAPI 3 schema |

### Sample responses

**GET /**
```json
{
  "name": "Kshetrapal AI & Geospatial Engine",
  "version": "1.0.0",
  "description": "Explainable Farm Credit & Risk Intelligence – AI & Geospatial Engine",
  "environment": "development"
}
```

**GET /health**
```json
{
  "status": "healthy",
  "service": "Kshetrapal AI & Geospatial Engine",
  "version": "1.0.0"
}
```

---

## Running Tests

```bash
# Windows (PowerShell)
.venv\Scripts\pytest -v

# macOS / Linux
.venv/bin/pytest -v
```

---

## Phase 2 – Synthetic Agricultural Dataset (complete)

`app/datasets/synthetic/` generates a reproducible, validated, **fully synthetic** parcel-level dataset for indicator engineering and ML. It includes parcels with WKT boundaries, five-season crop history, synthetic NDVI satellite proxies, irrigation, weather and drought, market access, and synthetic proxy loan outcomes.

```bash
# Windows (PowerShell) – 5,000-parcel pilot, seed 42 → data/synthetic/pilot/
.venv\Scripts\python -m app.datasets.synthetic --n-parcels 5000 --seed 42 --name pilot
```

Output layers are `raw/` (7 tables), `interim/` (indicators), `processed/model_features` (64 features + `target_high_risk`, no missing values) and `reports/` (data dictionary, quality report). Each table is written as CSV and Parquet. The run validates the data with 54 checks and exits non-zero if any fails.

Documentation (repo root `docs/03-data-and-ml/`):

| Document | Content |
|---|---|
| `synthetic_dataset_methodology.md` | Generation process, target methodology, leakage/fairness controls, missing values, limitations |
| `synthetic_data_dictionary.md` / `.csv` | Every column: type, unit, range, description, synthetic flag, training suitability |
| `synthetic_pilot_quality_report.md` | Quality report of the 5,000-parcel pilot |

> Synthetic outcomes are proxy labels and cannot establish real-world creditworthiness. NDVI values are simulated, not Sentinel-2 observations.

### Dependency notes

* `pyarrow` was added as the Parquet engine.
* `httpx2` is kept on purpose. Starlette 1.10 (FastAPI 0.168) `TestClient` imports `httpx2` first and falls back to `httpx` only with a `StarletteDeprecationWarning`. `httpx` stays as the standard client.

## Phase 3 – Risk Model, Evaluation & Explainability (complete)

> Trained on **synthetic** data with **proxy** labels. Outputs are decision support for a human reviewer. They are **not** automated approve/reject decisions.

### Train

```bash
# Windows (PowerShell) – needs the Phase 2 pilot in data/synthetic/pilot/ (about 1.5 min)
.venv\Scripts\python -m app.training
# options: --dataset-dir, --output-dir, --split-seed, --cv-folds, --sensitivity-splits, --fast
```

The command trains XGBoost and LightGBM and compares them, using a district-held-out split (13 train / 4 validation / 4 test districts) with district-grouped CV tuning on the training districts. It selects a model on validation ROC-AUC and evaluates the test districts once. It then writes `models/<version>/`:

- the native model file;
- `metadata.json`, `metrics.json`, `feature_columns.json`, `training_config.json`;
- `evaluation/`: evaluation and fairness reports, test predictions.

`models/LATEST` points to the active version. Current model: `3.0.0-xgboost-f101f302`, test-district ROC-AUC **0.703** (target 0.75 not met; see `docs/03-data-and-ml/model_evaluation_report.md` for the analysis).

### Serve

`uvicorn main:app --port 8000` loads the model at startup from `MODEL_ARTIFACTS_DIR`, or the version set in `MODEL_VERSION`. The app **never trains at startup**. If artifacts are missing or incompatible, the API still starts: `/api/v1/risk/health` reports `unavailable` and the risk endpoints return `503`.

| Variable | Default | Purpose |
|---|---|---|
| `MODEL_ARTIFACTS_DIR` | `models` | Artifact root (relative to the service directory) |
| `MODEL_VERSION` | *(empty → LATEST)* | Pin a model version |
| `TRAINING_DATASET_DIR` | `data/synthetic/pilot` | Training CLI default dataset |
| `RISK_BAND_MEDIUM_MIN` / `RISK_BAND_HIGH_MIN` | `0.15` / `0.30` | Risk-band probability thresholds (configurable; not lending policy) |
| `MAX_BATCH_SIZE` | `500` | Batch endpoint limit |
| `EXPLANATION_TOP_N` / `EXPLANATION_MIN_ABS_CONTRIBUTION` | `5` / `0.01` | Contributor list size, minimum log-odds contribution for a reason code |

### Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/model/info` | Model name, version, type, dataset hash, features, metrics, threshold, bands, synthetic warning |
| `GET` | `/api/v1/risk/health` | `200 ready` / `503 unavailable` with reason |
| `POST` | `/api/v1/risk/predict` | One parcel → probability, score 0–100, band, SHAP risk/protective contributors, reason codes |
| `POST` | `/api/v1/risk/predict/batch` | `{"records": [...]}` → per-record `ok` result or `error` with validation details |

The payload contains the 34 numeric history, parcel and loan-term features plus 4 categoricals, with an optional `parcel_id`. Location identifiers, landholding size and outcome fields are rejected (`extra="forbid"`). Ranges and cross-field consistency are validated, for example `cropped_seasons + fallow_seasons = 5`. The full example is in Swagger at `/docs`.

```bash
curl -s localhost:8000/api/v1/risk/predict -H "Content-Type: application/json" -d @parcel.json
```

```json
{
  "parcel_id": "SYN-GJ-MSN-000180",
  "model_version": "3.0.0-xgboost-f101f302",
  "predicted_probability": 0.714797,
  "risk_score": 71,
  "risk_band": "High",
  "top_risk_contributors": [{"feature": "vigour_mean_5s", "display_name": "Crop vigour", "value": 0.8396,
                             "contribution": 0.7099, "direction": "increases_risk"}, "..."],
  "protective_contributors": ["..."],
  "reason_codes": [{"code": "CRP01", "direction": "increases_risk", "text": "Lower crop vigour than typical",
                    "value": 0.8396, "training_median": 0.9568, "contribution": 0.7099}, "..."],
  "decision_support_notice": "Decision-support information for agricultural credit officers. This is NOT an automated lending decision ...",
  "synthetic_data_disclaimer": "Model trained on synthetic data with proxy outcome labels ..."
}
```

Documentation (repo root `docs/03-data-and-ml/`): `model_training_methodology.md`, `model_evaluation_report.md`, `shap_explainability_methodology.md`, `fairness_assessment_report.md`.

## Phase 4 – Geospatial & Agricultural Indicator Engine (complete)

> Indicators currently come from the **synthetic** Phase 2 records or from values supplied in the request. **No real Sentinel-2 imagery, weather, irrigation, market or road data has been processed.** Every response says which source was used.

`app/indicators/` validates a parcel boundary (WKT, any EPSG CRS) and calculates:
- geodesic area (never computed from degrees), perimeter and centroid;
- NDVI and crop-vigour features (zonal statistics from local GeoTIFFs via Rasterio, or synthetic NDVI proxy records);
- rainfall, temperature, heat-stress and drought features;
- irrigation and water availability;
- market and road accessibility.

It returns them with per-group provenance and converts them into the **exact Phase 3 model input** (59 encoded features, validated with the Phase 3 schema). The Phase 3 model is not retrained or modified.

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/indicators/health` | Readiness and data providers (synthetic / real-declared / request) |
| `POST` | `/api/v1/indicators/geometry/validate` | Validity, type, geodesic area, centroid, CRS info, messages |
| `POST` | `/api/v1/indicators/calculate` | Indicators, coverage, provenance, data quality, model input |
| `GET` | `/api/v1/indicators/{parcel_id}` | Last stored result (memory) or a calculation from the provider record |

```bash
curl -s localhost:8000/api/v1/indicators/geometry/validate -H "Content-Type: application/json" \
  -d '{"boundary_wkt": "POLYGON((75.70 30.95, 75.701 30.95, 75.701 30.951, 75.70 30.951, 75.70 30.95))"}'
# -> {"valid": true, "area_ha": 1.059389, "area_method": "geodesic area on the WGS84 ellipsoid (pyproj.Geod)", ...}

curl -s localhost:8000/api/v1/indicators/calculate -H "Content-Type: application/json" \
  -d '{"parcel_id": "SYN-PB-LDH-000001"}'
# -> indicators.{vegetation,weather_drought,irrigation,market_access} with provenance (is_synthetic: true),
#    data_quality, model_input.status = "ready", model_compatibility.compatible_with_loaded_model = true
```

`model_input.features` can be posted unchanged to `/api/v1/risk/predict`. A fully supplied request (boundary, `ndvi_seasons`, `crop_seasons`, `weather_seasons`, `irrigation`, `market`, `soil_type`, `loan_terms`) works for parcels that are not in the synthetic dataset; its values are labelled `user_supplied` (unverified). Missing indicators are reported as `insufficient_data` / `unavailable` and are never filled with synthetic values.

Optional local data (see `.env.example`):

| Variable | Default | Purpose |
|---|---|---|
| `INDICATOR_SYNTHETIC_DATASET_DIR` | `data/synthetic/pilot` | Synthetic provider (SHA-256 verified) |
| `NDVI_RASTER_DIR` | *(empty)* | Local NDVI GeoTIFFs + `catalog.json` (must declare `is_synthetic`) |
| `MARKETS_GEOJSON` / `ROADS_GEOJSON` | *(empty)* | Local market points / road lines (must declare `kshetrapal_metadata.is_synthetic`) |
| `PARCEL_MIN_AREA_HA` / `PARCEL_MAX_AREA_HA` | `0.01` / `100` | Plausible area range |
| `NDVI_MIN_PIXEL_COVERAGE` / `NDVI_MIN_VALID_ACQUISITIONS` | `0.6` / `3` | Raster coverage rules |
| `INDICATOR_CACHE_SIZE` | `1000` | In-memory result store (not persisted) |

New dependencies: `shapely==2.2.0` and `pyproj==3.8.0` (`rasterio` was already present). GeoPandas is not needed.

Documentation (`docs/03-data-and-ml/`): `geospatial_engine_architecture.md`, `parcel_geometry_methodology.md`, `ndvi_processing_methodology.md`, `weather_drought_methodology.md`, `agricultural_indicator_dictionary.md`, `data_provenance_and_limitations.md`.

## Phase 5 – End-to-End Farm Risk Assessment (complete)

> **Decision support only: no loan is approved or rejected.** The model was trained on synthetic data (district-held-out test ROC-AUC 0.703, below the 0.75 target), and indicators are synthetic or caller-supplied. Results are not verified real-world agricultural evidence.

`POST /api/v1/assessment/farm` runs the whole workflow in one call:
1. find or validate the parcel;
2. calculate the Phase 4 indicators (once);
3. check the model input: all 38 fields, the 59 encoded columns in order, no identifier or outcome fields, the prediction point, and road-distance compatibility;
4. score with the startup-loaded Phase 3 model;
5. explain with SHAP;
6. check that band, score and SHAP values are consistent with the probability.

The response contains parcel information, agricultural indicators, the risk prediction, the explanation, per-group data provenance and disclaimers.

| Status | When | Score? |
|---|---|---|
| `completed` | Every check passed | yes |
| `partially_available` | Indicators available, but missing or incompatible data, model unavailable, or SHAP failure | **no** |
| `failed` | Unknown parcel (404), invalid geometry or input (422), provider error (503) | no |

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/assessment/health` | Model, providers, storage backend, batch limit |
| `POST` | `/api/v1/assessment/farm` | One parcel, end to end |
| `POST` | `/api/v1/assessment/farm/batch` | Up to `ASSESSMENT_MAX_BATCH_SIZE` parcels, each independent |
| `GET` | `/api/v1/assessment/{assessment_id}` | Stored result (in memory) |

```bash
curl -s localhost:8000/api/v1/assessment/farm -H "Content-Type: application/json" \
  -d '{"parcel_id": "SYN-PB-LDH-000001", "loan_terms": {"loan_amount_inr": 97200, "loan_to_sof_ratio": 0.831}}'
# -> 200 {"status": "completed",
#         "risk_prediction": {"predicted_high_risk_probability": 0.059951, "risk_score": 6, "risk_band": "Low",
#                             "model_version": "3.0.0-xgboost-f101f302", ...},
#         "explainability": {"top_risk_increasing_contributors": [...], "top_protective_contributors": [...],
#                            "reason_codes": [{"code": "TMP02", ...}], "shap_values": {...}},
#         "agricultural_indicators": {...}, "data_provenance": {...}, "disclaimers": {...}}

curl -s localhost:8000/api/v1/assessment/farm -H "Content-Type: application/json" \
  -d '{"parcel_id": "FARM-UNKNOWN-9", "loan_terms": {"loan_amount_inr": 60000, "loan_to_sof_ratio": 0.9}}'
# -> 404 {"status": "failed", "error": {"code": "PARCEL_NOT_FOUND", ...}, "risk_prediction": null, ...}

curl -s localhost:8000/api/v1/assessment/farm/batch -H "Content-Type: application/json" \
  -d '{"items": [{"parcel_id": "SYN-PB-LDH-000001", "loan_terms": {"loan_amount_inr": 97200, "loan_to_sof_ratio": 0.831}},
                 {"parcel_id": "FARM-UNKNOWN-9", "loan_terms": {"loan_amount_inr": 1, "loan_to_sof_ratio": 1}}]}'
# -> 200 {"overall_status": "partial_success", "summary": {"total": 2, "completed": 1, "partially_available": 0, "failed": 1}, ...}
```

Key rules:
- **Road distance.** The model was trained on road-network market distance. A straight-line distance (from local map layers, or supplied as `straight_line`) or an undeclared one withholds the score with `INCOMPATIBLE_FEATURE_SOURCE`.
- **Farm area.** `loan_amount_per_ha` uses the recorded `farm_area_ha` for provider parcels (exactly the training definition) and the geodesic area for a supplied boundary. The basis is reported.
- **Loan terms.** Give `loan_amount_inr` plus `loan_to_sof_ratio` and/or `scale_of_finance_inr_ha`; contradictions are rejected. `financed_season` must be `RABI_2023_24`.
- **Storage.** Results are kept in memory (`ResultRepository` interface, `InMemoryResultRepository`): **not durable**, lost on restart and not shared between workers.

| Variable | Default | Purpose |
|---|---|---|
| `ASSESSMENT_MAX_BATCH_SIZE` | `50` | Items per batch request |
| `ASSESSMENT_CACHE_SIZE` | `1000` | In-memory assessment results |

Documentation (`docs/04-application/`): `farm_risk_assessment_workflow.md`, `assessment_api_reference.md`, `assessment_data_provenance.md`.
