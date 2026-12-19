# Farm Risk Assessment Workflow (Kshetrapal Phase 5)

> **Decision support only.** The assessment returns indicators, a model risk estimate and its explanation. It never approves, rejects or prices a loan. The model was trained on **synthetic** data (headline 10-split district-held-out test ROC-AUC **0.800**, fixed-seed split 0.751 — both above the 0.75 target), and today's indicators are synthetic or caller-supplied. Nothing in a response is verified real-world agricultural evidence.

One call, `POST /api/v1/assessment/farm`, replaces the two-step "calculate indicators, then predict" flow. Code: `services/ai-geo-engine/app/assessment/`.

## 1. Architecture

```
POST /api/v1/assessment/farm ─► app/api/v1/assessment.py   (HTTP ⇄ service only; schemas in app/schemas/assessment.py)
                                        │
                                        ▼
                       FarmAssessmentService (app/assessment/service.py)
   ┌──────────────────────────────────────────────────────────────────────────────────────┐
   │ 1. parcel lookup        provider record? boundary supplied?  ──no──► failed PARCEL_NOT_FOUND
   │ 2. indicators           IndicatorEngine.calculate()  (Phase 4, called ONCE per assessment)
   │                         geometry ─ NDVI/vigour ─ weather/drought ─ irrigation ─ market ─ model input
   │                         invalid geometry / input ──► failed INVALID_GEOMETRY / INVALID_INDICATOR_INPUT
   │ 3. compatibility        compatibility.run_checks()  (8 checks, 6 blocking)
   │                         any blocking failure ──► partially_available (indicators, NO score)
   │ 4. prediction           RiskModelService.predict()  (Phase 3 model loaded once at startup)
   │ 5. explanation          SHAP TreeExplainer inside predict(); failure ──► partially_available
   │ 6. consistency          band ↔ probability, score ↔ probability, SHAP additivity
   │ 7. response + storage   ResultRepository (in-memory implementation)
   └──────────────────────────────────────────────────────────────────────────────────────┘
```

Indicator, feature and prediction logic is **reused, not duplicated**:
- `IndicatorEngine.calculate` produces the indicators and the validated Phase 3 model input (`app/indicators/model_input.py`).
- `RiskModelService.predict` produces probability, band, SHAP values and reason codes.

The service adds orchestration, the compatibility checks, statuses, response shaping and storage.

## 2. Statuses

| Status | Meaning | HTTP (single) | Contains |
|---|---|---|---|
| `completed` | All indicators valid, all blocking checks passed, prediction and explanation consistent | 200 | Everything |
| `partially_available` | Useful information, but a prediction cannot be produced safely | 200 | Parcel, indicators, checks, provenance. `risk_prediction` and `explainability` are `null` |
| `failed` | The assessment could not be carried out | 404 / 422 / 503 / 500 | `error`, disclaimers |

**A score is never returned unless the status is `completed`.**

## 3. Error codes

| Code | Status | Cause |
|---|---|---|
| `INVALID_REQUEST` | failed (422) | Batch item failed schema validation (single requests get FastAPI's 422) |
| `PARCEL_NOT_FOUND` | failed (404) | Unknown parcel and no `boundary_wkt` |
| `INVALID_GEOMETRY` | failed (422) | Boundary rejected by the Phase 4 geometry checks |
| `INVALID_INDICATOR_INPUT` | failed (422) | Inconsistent supplied indicator data (e.g. outcome season, contradictory irrigation) |
| `PROVIDER_ERROR` | failed (503) | Record provider unavailable |
| `INTERNAL_ERROR` | failed (500) | Unexpected error (logged with a traceback; no internals in the response) |
| `INSUFFICIENT_INDICATOR_DATA` | partially_available | One or more of the 38 inputs could not be produced; the response lists them |
| `INVALID_MODEL_INPUT` | partially_available | Phase 3 schema validation failed, e.g. inconsistent loan terms |
| `INCOMPATIBLE_FEATURE_SOURCE` | partially_available | `distance_to_market_km` is not a road-network distance |
| `FEATURE_SCHEMA_MISMATCH` | partially_available | Encoded columns or the loaded model's feature list differ from the contract |
| `PREDICTION_POINT_MISMATCH` | partially_available | Observation window is not the five history seasons |
| `MODEL_UNAVAILABLE` | partially_available | No model loaded |
| `EXPLANATION_FAILED` | partially_available | SHAP failed or was inconsistent with the probability, so no score |
| `PREDICTION_FAILED` | partially_available | Unexpected model error |

## 4. Pre-prediction checks (`app/assessment/compatibility.py`)

| Check | Blocking | Rule |
|---|---|---|
| `required_features_present_and_valid` | yes | All 38 API fields present and valid against Phase 3 `ParcelFeatures`. Nothing is imputed or substituted |
| `feature_names_and_order` | yes | Fields in contract order; encode to exactly the 59 `MODEL_FEATURES` columns, in order |
| `loaded_model_feature_schema` | yes | Loaded model's saved `feature_names` equal the contract (read-only) |
| `no_identifier_location_or_outcome_inputs` | yes | No parcel id, district, coordinates, area, loan amount or outcome field among the inputs |
| `prediction_point` | yes | Indicators cover Kharif 2021 to Kharif 2023 only; the financed season is Rabi 2023-24 (unobserved) |
| `market_distance_definition` | yes | `distance_to_market_km` must be a road-network distance (see 5) |
| `loan_amount_per_ha_area_basis` | no | Reports which area was used (see 6) |
| `within_training_range` | no | Warns when a numeric input lies outside the training-split minimum and maximum (extrapolation) |

### Loan terms

- The caller supplies `loan_amount_inr` plus `loan_to_sof_ratio` and/or `scale_of_finance_inr_ha`.
- Phase 2 defines `loan_amount_inr = farm_area_ha × scale_of_finance × loan_to_sof_ratio`:
  - if only the scale of finance is given, the ratio is derived from it;
  - if both are given, they must agree within `0.01 + 2%`, which allows for Phase 2's rounding of loan amounts to 100 INR. Otherwise the result is `INVALID_MODEL_INPUT`.
- `financed_season` must be `RABI_2023_24`, the only prediction point the model supports.
- Loan terms are never taken from the synthetic records in an assessment.

## 5. Road-distance compatibility

The Phase 3 model was trained on Phase 2's `distance_to_market_km`, defined as **road distance**. Every market-access result now carries `distance_to_market_method`:

| Market source | Method | Used as model feature? |
|---|---|---|
| Synthetic Phase 2 record | `road_network` (training definition) | Yes |
| Caller-supplied, declared `distance_to_market_method: "road_network"` | `road_network` (unverified) | Yes, labelled unverified |
| Caller-supplied, declared `straight_line` | `straight_line` | **No**: `INCOMPATIBLE_FEATURE_SOURCE` |
| Caller-supplied, no method declared | `unspecified` | **No**: `INCOMPATIBLE_FEATURE_SOURCE` |
| Local GeoJSON layers (Phase 4 vector provider) | `straight_line` | **No**: `INCOMPATIBLE_FEATURE_SOURCE` |

The straight-line value is still shown in `agricultural_indicators.market_road_access`, labelled, but no score is produced from it. A verified road-network routing provider would report `road_network` and be accepted. None exists yet.

`distance_to_paved_road_km` is defined in Phase 2 as plain "distance to the nearest all-weather road", not a network distance, so the geodesic distance is compatible.

## 6. Farm area and `loan_amount_per_ha`

Phase 3 defines `loan_amount_per_ha = loan_amount_inr / farm_area_ha`, using the recorded area. Phase 2 drew boundaries with a spherical metres-per-degree constant, so their geodesic area is 0.46% smaller on average (0.30–0.66%).

**Chosen approach** (`select_model_area` in `app/indicators/model_input.py`):

| Case | Area used | Basis label |
|---|---|---|
| Provider parcel, its own recorded boundary | Recorded `farm_area_ha` | `recorded_farm_area_ha` |
| Caller-supplied `boundary_wkt` | Geodesic area of that boundary | `geodesic_boundary_area` |

Effect, verified on all 5,000 pilot parcels:
- With the Phase 4 geodesic basis, `loan_amount_per_ha` was 0.46% higher than in training.
- With the recorded basis, it matches the training table exactly (max difference 0.0).

The response reports both areas (`parcel.farm_area_ha`, `geodesic_area_ha`, `recorded_area_ha`, `geodesic_vs_recorded_pct`) and the basis. The model and its feature definition are unchanged.

## 7. Verification on the pilot dataset (model 3.0.0-xgboost-f101f302)

- Every one of the 5,000 pilot parcels, assessed with its proposed loan terms, finished as `completed`.
- Compared with scoring the Phase 3 training rows directly:
  - mean |Δp| 1.7e-6;
  - risk band identical for 100% of parcels;
  - 2 parcels differ by more than 1e-5 (max 0.0069), where `vigour_mean_5s` differs by 1e-5 because of NDVI rounding and crosses a tree split.
- 991 parcels raise the non-blocking `within_training_range` warning. These are mostly validation and test-district parcels whose values exceed the training-split range.
- Throughput was about 47 ms per assessment in-process, including SHAP.

## 8. Batch

`POST /api/v1/assessment/farm/batch` accepts at most `ASSESSMENT_MAX_BATCH_SIZE` items (default 50).
- Each item is validated and assessed **independently**: an invalid, unknown or insufficient item fails alone, and its index is preserved.
- `overall_status` is `all_completed`, `partial_success` or `all_failed`, and `summary` counts each status.

## 9. Reliability and logging

- The model and indicator providers load once at startup (FastAPI lifespan). A missing model makes assessments `partially_available` (`MODEL_UNAVAILABLE`); it does not crash the service.
- The assessment routes are synchronous functions, so FastAPI runs them in its threadpool and CPU-bound scoring does not block the event loop.
- One log line per assessment: `assessment id=<uuid> parcel_ref=<sha256 prefix> status=<…> codes=<…> synthetic=<bool> duration_ms=<…>`. Parcel ids appear only as a non-reversible hash. Loan amounts, boundaries and coordinates are never logged.

## 10. Storage

See `assessment_data_provenance.md` §5. Results are kept in an **in-memory** repository only: lost on restart, not shared between workers, not durable.
