# Agricultural Indicator Dictionary (Kshetrapal Phase 4)

Each indicator below is produced by `POST /api/v1/indicators/calculate` and maps **one-to-one, with the same name, unit and meaning**, onto a Phase 3 model input (`app/scoring/feature_contract.py`). The categorical features are one-hot encoded by the Phase 3 encoder into the 59 model columns.

"Current source" describes this deployment: **SYN** = synthetic Phase 2 record, **REQ** = supplied in the request, **RAS** = local NDVI raster catalog, **VEC** = local GeoJSON layers.

| Indicator (= model feature) | Group | Unit / type | Definition | Calculated by engine? | Current source | Real data ready? |
|---|---|---|---|---|---|---|
| `ndvi_mean_5s` | vegetation | NDVI, float | Mean of 5 season means | yes | SYN, REQ, RAS | yes (rasters) |
| `ndvi_min_5s` | vegetation | NDVI | Min of season minima | yes | SYN, REQ, RAS | yes |
| `ndvi_max_5s` | vegetation | NDVI | Max of season maxima | yes | SYN, REQ, RAS | yes |
| `ndvi_seasonal_std_5s` | vegetation | NDVI | Std of season means | yes | SYN, REQ, RAS | yes |
| `ndvi_intra_season_std_mean` | vegetation | NDVI | Mean within-season std | yes | SYN, REQ, RAS | yes |
| `ndvi_trend_slope` | vegetation | NDVI / season | OLS slope of season means | yes | SYN, REQ, RAS | yes |
| `vigour_mean_5s` / `_min_5s` / `_std_5s` | vegetation | ratio | Crop vigour (ndvi_max / crop reference peak) over cropped seasons | yes | SYN, REQ, RAS | yes (needs crop history) |
| `vigour_trend_slope` | vegetation | ratio / season | OLS slope over cropped seasons | yes | SYN, REQ, RAS | yes |
| `poor_vigour_seasons` | vegetation | count (int) | Cropped seasons with vigour < 0.70 | yes | SYN, REQ, RAS | yes |
| `cropped_seasons` / `fallow_seasons` | vegetation | count (int) | From crop history; sum = 5 | yes | SYN, REQ | crop history must be supplied |
| `crop_diversity_count` | vegetation | count (int) | Distinct crops grown | yes | SYN, REQ | crop history must be supplied |
| `primary_crop` | vegetation | category | Most frequent crop (FALLOW if none) | yes | SYN, REQ | crop history must be supplied |
| `rainfall_dev_mean_pct` / `_std_pct` / `_min_pct` | weather_drought | % | Statistics of (rain/normal − 1) × 100 | yes | SYN, REQ | provider interface only |
| `tmax_mean_c` | weather_drought | °C | Mean seasonal Tmax | yes | SYN, REQ | provider interface only |
| `tmax_anomaly_std_c` | weather_drought | °C | Std of seasonal anomalies | yes | SYN, REQ | provider interface only |
| `heat_stress_days_mean` | weather_drought | days / season | Days > 35 °C (Kharif) / 32 °C (Rabi) | yes (from daily Tmax if given) | SYN, REQ | provider interface only |
| `drought_index_mean` / `_max` | weather_drought | index | SPI-like regional drought index | yes (aggregation; index from SPI + anomaly available) | SYN, REQ | provider interface only |
| `drought_exposure_seasons` / `severe_drought_seasons` | weather_drought | count (int) | Seasons at level ≥ 2 / ≥ 3 | yes | SYN, REQ | provider interface only |
| `irrigation_available` | irrigation | bool | Any irrigation source | validated | SYN, REQ | needs a verified registry |
| `irrigation_type` | irrigation | category | CANAL / TUBEWELL / OPEN_WELL / DRIP_SPRINKLER / TANK / NONE | validated | SYN, REQ | needs a verified registry |
| `irrigation_reliability` | irrigation | fraction | Share of crop water demand met | validated | SYN, REQ | needs a verified registry |
| `irrigated_area_fraction` | irrigation | fraction | Irrigable share of the parcel | validated | SYN, REQ | needs a verified registry |
| `water_availability_index` | irrigation | index 0–1 | Mean of seasonal water availability | yes (mean, or formula) | SYN, REQ | needs rainfall + irrigation |
| `distance_to_market_km` | market_access | km | Nearest market (Phase 2: road distance) | yes (geodesic, straight line) | SYN, REQ, VEC | yes (layers); straight-line caveat |
| `distance_to_paved_road_km` | market_access | km | Nearest all-weather road | yes (geodesic) | SYN, REQ, VEC | yes (layers) |
| `road_type` | market_access | category | Class of nearest road | yes | SYN, REQ, VEC | yes (layers) |
| `road_access_index` | market_access | index 0–1 | score × exp(−paved km / 8) | yes | SYN, REQ, VEC | yes |
| `market_access_index` | market_access | index 0–1 | 0.6 exp(−market km / 30) + 0.4 road index | yes | SYN, REQ, VEC | yes |
| `soil_type` | static | category | ALLUVIAL / BLACK_COTTON / RED_LATERITE / ARID_SANDY | — | SYN, REQ | needs a soil map |
| `loan_to_sof_ratio` | loan terms | ratio | Proposed loan / scale of finance | — | SYN (proposed terms), REQ | from the lender at sanction |
| `loan_amount_per_ha` | loan terms | INR / ha | Proposed loan / parcel area: recorded `farm_area_ha` for provider parcels (training definition), geodesic area for a supplied boundary (Phase 5) | yes | SYN, REQ | from the lender at sanction |

**Not produced, by design:** `parcel_id`, district, village or coordinates as model inputs, `farm_area_ha`, `loan_amount_inr`, `annual_rainfall_normal_mm`, the imputation counters, and anything from the outcome season. The provider never loads repayment or outcome columns.

## Other response fields

- **Geometry:** `area_ha` (geodesic), `perimeter_m`, `centroid`, `bounds_wgs84`, `utm_cross_check`, `crs`.
- **Per season:** NDVI statistics with valid and scheduled observations and status; crop type and vigour; rainfall, deviation, Tmax, anomaly, heat days, drought index and class; seasonal water availability.
- **`data_quality`:** `overall_status` (`complete` or `partial`), `group_status`, `uses_synthetic_data`, `uses_real_declared_data`, `uses_unverified_supplied_data`, `imputed_values`, `insufficient_coverage`, `messages`.
- **`model_input`:**
  - `status`: `ready`, `unavailable` (with `missing_features`) or `invalid` (with schema `errors`);
  - `features`: the 38 Phase 3 API fields in contract order;
  - `encoded_feature_count` (59) and `loan_amount_per_ha_basis`.
- **`model_compatibility`:** `compatible_with_loaded_model` compares the contract with the loaded model's saved `feature_names`. It is read-only: model artifacts are never modified.

## Compatibility verification (all 5,000 pilot parcels)

- `model_input.status = ready` for 5,000 of 5,000 parcels. The encoded columns equal the 59 Phase 3 columns in order.
- 58 features match `processed/model_features` within 1e-4. In Phase 4, `loan_amount_per_ha` was 0.30–0.66% higher (mean 0.46%) because it used the geodesic area.
- **Phase 5 update:** provider parcels now use their recorded `farm_area_ha` (the training definition), so `loan_amount_per_ha` matches the training table exactly. A caller-supplied boundary still uses its geodesic area. `parcel_area.model_area_basis` reports which was used (see `docs/04-application/assessment_data_provenance.md`).
- Scoring with model `3.0.0-xgboost-f101f302` changes probability by at most 0.016 (mean 0.00009). 99.94% of parcels keep the same risk band.
- 260 parcels include at least one flagged synthetic-imputed seasonal value (the same values Phase 2 used for training).
