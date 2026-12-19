# Assessment API Reference (Kshetrapal Phase 5)

Base path: `/api/v1/assessment`. Interactive schema: `/docs` (OpenAPI). All responses include `disclaimers`. **No endpoint approves or rejects a loan.**

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Model, indicator providers, storage backend, batch limit |
| `POST` | `/farm` | Assess one parcel end to end |
| `POST` | `/farm/batch` | Assess up to `ASSESSMENT_MAX_BATCH_SIZE` parcels independently |
| `GET` | `/{assessment_id}` | Stored assessment (in-memory; 32-hex id) |

## POST /farm: request

| Field | Type | Required | Notes |
|---|---|---|---|
| `parcel_id` | string (≤ 64, `[A-Za-z0-9._:-]`) | yes | |
| `loan_terms.loan_amount_inr` | number > 0 | yes | Proposed amount |
| `loan_terms.loan_to_sof_ratio` | number (0, 5] | one of these two | Proposed amount / (scale of finance × area) |
| `loan_terms.scale_of_finance_inr_ha` | number > 0 | one of these two | Used to derive or cross-check the ratio |
| `loan_terms.financed_crop` | crop (not FALLOW) | no | Informational, not a model input |
| `loan_terms.financed_season` | string | no | Must be `RABI_2023_24` (default) |
| `boundary_wkt`, `crs_epsg` | WKT, EPSG | no | Required for parcels not held by a provider |
| `declared_area_ha`, `soil_type` | | no | |
| `sources` | `{ndvi, crop_history, weather, irrigation, market}` | no | `auto` (default), `supplied`, `synthetic`, `raster` / `vector` |
| `ndvi_seasons`, `crop_seasons`, `weather_seasons`, `irrigation`, `market` | Phase 4 schemas | no | Caller-supplied indicator data (labelled `user_supplied`) |
| `market.distance_to_market_method` | `road_network` / `straight_line` | needed for a supplied market | Only `road_network` can feed the model |
| `store_result` | bool | no | Default `true` (in-memory) |

Unknown fields are rejected (422).

```json
{
  "parcel_id": "SYN-PB-LDH-000001",
  "loan_terms": {"loan_amount_inr": 97200, "loan_to_sof_ratio": 0.831}
}
```

## POST /farm: response (completed, abridged; real output)

```json
{
  "assessment_id": "3f0c…(32 hex)",
  "status": "completed",
  "assessment_version": "5.0.0",
  "error": null,
  "issues": [{"code": "WARNING", "severity": "warning", "check": "within_training_range",
              "message": "1 input(s) outside the training range; the model is extrapolating for them"}],
  "parcel": {"parcel_id": "SYN-PB-LDH-000001", "farm_area_ha": 2.127, "farm_area_basis": "recorded_farm_area_ha",
             "geodesic_area_ha": 2.120162, "recorded_area_ha": 2.127, "geodesic_vs_recorded_pct": -0.321,
             "geometry_valid": true, "geometry_type": "Polygon", "soil_type": "ALLUVIAL",
             "held_by_record_provider": true, "boundary_source": "kshetrapal_phase2_synthetic:pilot", "...": "..."},
  "loan_terms": {"loan_amount_inr": 97200.0, "loan_to_sof_ratio": 0.831, "loan_amount_per_ha": 45698.17,
                 "loan_amount_per_ha_basis": "loan_amount_inr / parcel area (recorded_farm_area_ha)",
                 "financed_season": "RABI_2023_24", "provenance": {"source_type": "user_supplied", "...": "..."}},
  "agricultural_indicators": {
    "crop_vegetation_health": {"status": "ok", "values": {"vigour_mean_5s": "…", "primary_crop": "…"}, "seasons": ["…"]},
    "seasonal_ndvi":          {"status": "ok", "values": {"ndvi_mean_5s": "…"}, "seasons": ["5 × {ndvi_mean, …, valid_observations}"]},
    "irrigation":             {"status": "ok", "values": {"irrigation_type": "…", "water_availability_index": "…"}},
    "rainfall_drought":       {"status": "ok", "values": {"rainfall_dev_mean_pct": "…", "drought_index_max": "…"}},
    "temperature_heat_stress":{"status": "ok", "values": {"tmax_mean_c": "…", "heat_stress_days_mean": "…"}},
    "market_road_access":     {"status": "ok", "values": {"distance_to_market_km": "…"},
                               "distance_to_market_method": "road_network"}
  },
  "model_input_validation": {"status": "passed", "model_input_status": "ready", "required_input_fields": 38,
                             "expected_encoded_features": 59, "checks": ["8 × {name, passed, blocking, detail, error_code, data}"],
                             "missing_features": [], "features": {"…38 fields in contract order…": "…"}},
  "risk_prediction": {"predicted_high_risk_probability": 0.059951, "risk_score": 6,
                      "risk_score_scale": "0-100 = predicted probability x 100", "risk_band": "Low",
                      "risk_band_thresholds": {"medium_min": 0.15, "high_min": 0.3},
                      "model_name": "…", "model_version": "3.0.0-xgboost-f101f302", "...": "..."},
  "explainability": {
    "top_risk_increasing_contributors": [{"feature": "tmax_anomaly_std_c", "contribution": 0.28379, "...": "..."}],
    "top_protective_contributors": [{"feature": "vigour_mean_5s", "contribution": -0.44691, "...": "..."}],
    "reason_codes": [{"code": "TMP02", "text": "More variable seasonal temperatures than typical",
                      "value": 1.1141, "training_median": 0.6179, "contribution": 0.2838, "...": "..."}],
    "shap_values": {"vigour_mean_5s": -0.44691, "...": "…"}, "base_value_log_odds": "…",
    "consistency": {"passed": true, "shap_additivity_error_log_odds": 1.4e-05, "...": "..."}},
  "data_provenance": {"indicator_groups": {"seasonal_ndvi": {"source": "kshetrapal_phase2_synthetic:pilot",
                       "is_synthetic": true, "observation_period": ["KHARIF_2021", "…", "KHARIF_2023"],
                       "coverage_sufficient": true, "imputed": false, "limitations": ["Synthetic NDVI proxy values, NOT Sentinel-2 …"]},
                       "...": "…"}, "parcel_geometry": {"…": "…"}, "summary": {"…": "…"}, "sources": ["…"]},
  "disclaimers": {"decision_support": "…NOT an automated lending decision…",
                  "not_an_automated_lending_decision": "…", "synthetic_data": "…",
                  "this_assessment": "This assessment uses SYNTHETIC indicator data…",
                  "model_performance": "District-held-out test ROC-AUC: 10-split mean 0.800, fixed-seed 0.751 (target 0.75 met); scores are indicative only."},
  "limitations": ["…"],
  "storage": {"backend": "in_memory", "durable": false, "shared_across_workers": false, "stored": true, "...": "..."},
  "processing_ms": 84.3
}
```

## Failed and partial examples (real outputs, live server)

| Request | HTTP | Status | `error.code` | Message |
|---|---|---|---|---|
| Self-intersecting `boundary_wkt` | 422 | failed | `INVALID_GEOMETRY` | Parcel geometry is invalid (details: `Self-intersection[…]`) |
| `parcel_id: FARM-UNKNOWN-9`, no boundary | 404 | failed | `PARCEL_NOT_FOUND` | Parcel 'FARM-UNKNOWN-9' is not held by any configured provider; supply boundary_wkt and indicator data to assess it |
| New parcel with only a boundary and loan terms | 200 | partially_available | `INSUFFICIENT_INDICATOR_DATA` | 35 required feature(s) could not be produced; missing values are not imputed or substituted |
| Supplied market with `distance_to_market_method: straight_line` | 200 | partially_available | `INCOMPATIBLE_FEATURE_SOURCE` | distance_to_market_km is a straight-line distance; the model was trained on road-network distance… |
| `loan_to_sof_ratio` contradicting `scale_of_finance_inr_ha` | 200 | partially_available | `INVALID_MODEL_INPUT` | Model input failed validation: loan_to_sof_ratio … is inconsistent with … |
| `loan_terms` missing / `financed_season: KHARIF_2024` | 422 | (FastAPI validation) | — | `{"error": "Validation error", "detail": […]}` |

In every non-completed case `risk_prediction` and `explainability` are `null`.

## POST /farm/batch

Request: `{"items": [<FarmAssessmentRequest>, …]}`, 1 to `ASSESSMENT_MAX_BATCH_SIZE` items. More items, or none, returns 422. Items are validated individually, so a malformed item becomes a `failed` result with `INVALID_REQUEST`.

```json
{"batch_id": "…", "overall_status": "partial_success",
 "summary": {"total": 3, "completed": 1, "partially_available": 0, "failed": 2},
 "results": [{"index": 0, "parcel_id": "SYN-PB-LDH-000001", "status": "completed", "...": "full assessment"},
             {"index": 1, "parcel_id": "FARM-UNKNOWN-9", "status": "failed", "error": {"code": "PARCEL_NOT_FOUND", "...": "..."}},
             {"index": 2, "parcel_id": "SYN-PB-LDH-000001", "status": "failed",
              "error": {"code": "INVALID_REQUEST", "details": [{"loc": ["loan_terms"], "msg": "Field required"}]}}],
 "disclaimers": {"…": "…"}}
```

## GET /{assessment_id}

Returns the stored document with `storage.retrieval = "stored_result"`. Responses:
- 404 if the id is not in memory (results do not survive restarts, are not shared between workers, and are evicted beyond `ASSESSMENT_CACHE_SIZE`);
- 422 for a malformed id.

Failed assessments and `store_result: false` requests are not stored.

## GET /health

`status` is:
- `ready` when the model is loaded and all providers are available;
- `degraded` when only part of the system works;
- `unavailable` when neither works.

The response also includes model health, the indicator providers, the storage description (`durable: false`) and `max_batch_size`.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `ASSESSMENT_MAX_BATCH_SIZE` | 50 | Items per batch request |
| `ASSESSMENT_CACHE_SIZE` | 1000 | In-memory assessment results kept |

The Phase 3 and 4 variables (`MODEL_ARTIFACTS_DIR`, `RISK_BAND_*`, `INDICATOR_*`, `NDVI_*`, `MARKETS_GEOJSON`, …) apply unchanged.
