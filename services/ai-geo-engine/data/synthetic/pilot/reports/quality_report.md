# Synthetic Dataset Quality Report - `pilot`

Generated 2026-12-18T14:38:40Z | seed `42` | **54/54 checks passed**

> All records are synthetic. NDVI values are simulated satellite proxies, not Sentinel-2 observations. Credit outcomes are proxy labels and cannot establish real-world creditworthiness.

## Size

| Metric | Value |
|---|---|
| Parcels | 5,000 |
| Seasons per parcel | 5 |
| Seasonal records per seasonal table | 25,000 |
| Seasonal records, all 3 seasonal tables | 75,000 |
| States / districts / villages | 13 / 21 / 125 |
| Model features | 64 |

| Table | Rows |
|---|---|
| `parcels` | 5,000 |
| `crop_history` | 25,000 |
| `seasonal_ndvi` | 25,000 |
| `irrigation` | 5,000 |
| `weather_seasonal` | 25,000 |
| `market_access` | 5,000 |
| `credit_outcomes` | 5,000 |
| `agri_indicators` | 5,000 |
| `weather_drought_indicators` | 5,000 |
| `model_features` | 5,000 |

## Seasons

| # | Season | Type | Role |
|---|---|---|---|
| 1 | KHARIF_2021 | KHARIF | history (exported) |
| 2 | RABI_2021_22 | RABI | history (exported) |
| 3 | KHARIF_2022 | KHARIF | history (exported) |
| 4 | RABI_2022_23 | RABI | history (exported) |
| 5 | KHARIF_2023 | KHARIF | history (exported) |
| 6 | RABI_2023_24 | RABI | outcome (internal only) |

## Target (proxy label)

*1 = synthetic loan reached >= 90 days past due or was restructured within 12 months*

- Prevalence: **17.52%** (876 positive / 4,124 negative)
- Restructured share of positives: 28.6%
- Prevalence irrigated vs not: 10.0% vs 31.5%

| Drought-exposure seasons | Parcels | Prevalence |
|---|---|---|
| 0 | 1,458 | 12.3% |
| 1 | 1,657 | 11.3% |
| 2 | 935 | 24.4% |
| 3 | 950 | 29.7% |

| State | Parcels | Prevalence |
|---|---|---|
| Andhra Pradesh | 491 | 29.5% |
| Bihar | 245 | 12.7% |
| Gujarat | 425 | 16.7% |
| Haryana | 477 | 7.5% |
| Karnataka | 460 | 26.3% |
| Madhya Pradesh | 461 | 11.1% |
| Maharashtra | 495 | 20.0% |
| Punjab | 516 | 13.6% |
| Rajasthan | 227 | 26.0% |
| Tamil Nadu | 209 | 6.2% |
| Telangana | 253 | 34.0% |
| Uttar Pradesh | 505 | 13.7% |
| West Bengal | 236 | 10.6% |

## Learnability / leakage diagnostics

- Observable-signal AUC ceiling: **0.831**
- Generator true-probability AUC: 0.837
- Max single-feature AUC: 0.725
- observable_signal_auc_ceiling is the AUC of the generator's own observable risk score; a model trained on the exported features should not be expected to exceed it materially. Values well above it would indicate leakage or overfitting.

| Feature | Univariate AUC |
|---|---|
| `ndvi_mean_5s` | 0.725 |
| `ndvi_intra_season_std_mean` | 0.720 |
| `water_availability_index` | 0.716 |
| `vigour_mean_5s` | 0.716 |
| `vigour_min_5s` | 0.711 |
| `ndvi_max_5s` | 0.694 |
| `irrigated_area_fraction` | 0.678 |
| `irrigation_reliability` | 0.673 |
| `irrigation_available` | 0.668 |
| `irrigation_type__none` | 0.668 |

## Missing values

- Raw seasonal NDVI missing (cloud gaps): 14 (0.056%) - imputed in the interim layer
- Raw seasonal rainfall missing (gauge gaps): 252 (1.008%) - imputed in the interim layer
- Structural null sowing/harvest dates (fallow seasons): 2,083
- Interim missing cells: 0 | Processed missing cells: 0

## Distributions

- **crop_type_share**: RICE 23.2%, COTTON 12.9%, WHEAT 11.7%, CHICKPEA 9.0%, FALLOW 8.3%, MAIZE 6.8%, SOYBEAN 6.4%, GROUNDNUT 5.6%, MUSTARD 5.5%, PEARL_MILLET 4.0%, SORGHUM 3.2%, PIGEON_PEA 3.1%
- **irrigation_type_share**: NONE 34.9%, TUBEWELL 33.0%, CANAL 21.5%, OPEN_WELL 5.9%, DRIP_SPRINKLER 3.0%, TANK 1.8%
- **drought_class_share**: NONE 60.8%, MILD 13.7%, MODERATE 12.4%, SEVERE 9.9%, EXTREME 3.3%
- **vigour_class_share**: GOOD 43.4%, EXCELLENT 31.5%, FAIR 14.6%, NOT_APPLICABLE 8.3%, POOR 2.1%, UNOBSERVED 0.1%
- **road_type_share**: PAVED_ALL_WEATHER 59.2%, GRAVEL 23.9%, KUCHCHA 16.9%
- **parcels_by_state**: Punjab 516, Uttar Pradesh 505, Maharashtra 495, Andhra Pradesh 491, Haryana 477, Madhya Pradesh 461, Karnataka 460, Gujarat 425, Telangana 253, Bihar 245, West Bengal 236, Rajasthan 227, Tamil Nadu 209

## Validation checks

| Check | Category | Result | Detail |
|---|---|---|---|
| `parcel_count_matches_config` | uniqueness | PASS | 5000 parcels (config 5000) |
| `unique_parcel_ids` | uniqueness | PASS | 5000 unique of 5000 |
| `one_row_per_parcel[irrigation]` | uniqueness | PASS | 5000 rows, unique=True |
| `one_row_per_parcel[market_access]` | uniqueness | PASS | 5000 rows, unique=True |
| `one_row_per_parcel[credit_outcomes]` | uniqueness | PASS | 5000 rows, unique=True |
| `one_row_per_parcel[agri_indicators]` | uniqueness | PASS | 5000 rows, unique=True |
| `one_row_per_parcel[weather_drought_indicators]` | uniqueness | PASS | 5000 rows, unique=True |
| `one_row_per_parcel[model_features]` | uniqueness | PASS | 5000 rows, unique=True |
| `unique_loan_ids` | uniqueness | PASS | one synthetic loan per parcel |
| `no_duplicate_parcel_rows` | duplicates | PASS | 0 duplicate attribute rows |
| `no_duplicate_coordinates` | duplicates | PASS | 0 duplicate centroids |
| `no_duplicate_season_records[crop_history]` | duplicates | PASS | 25000 parcel-season rows |
| `no_duplicate_season_records[seasonal_ndvi]` | duplicates | PASS | 25000 parcel-season rows |
| `no_duplicate_season_records[weather_seasonal]` | duplicates | PASS | 25000 parcel-season rows |
| `no_duplicate_feature_rows` | duplicates | PASS | 0 duplicate model rows |
| `coordinates_within_india_bbox` | geography | PASS | lat [10.5859, 31.2129], lon [70.4521, 88.0359] |
| `coordinates_within_assigned_district` | geography | PASS | max offset 0.390 deg from district centroid |
| `boundary_polygons_valid` | geography | PASS | max area error 0.036%, max centroid offset 1.46e-14 deg |
| `ndvi_values_in_valid_range` | ndvi | PASS | seasonal mean NDVI [0.083, 0.817], max NDVI 0.950 |
| `ndvi_min_le_mean_le_max` | ndvi | PASS | ordering holds for every observed season |
| `ndvi_missing_only_when_insufficient_obs` | ndvi | PASS | 14 seasons below 3 clear acquisitions |
| `ndvi_tagged_as_synthetic_proxy` | ndvi | PASS | source column == SYNTHETIC_SATELLITE_PROXY |
| `fallow_ndvi_below_cropped_ndvi` | ndvi | PASS | fallow mean 0.180 vs cropped mean 0.428 |
| `rainfall_valid_and_consistent` | weather | PASS | rainfall [6.0, 2237.4] mm |
| `temperature_valid` | weather | PASS | tmax [21.9, 39.0] C, tmin [8.2, 31.0] C |
| `drought_fields_consistent` | weather | PASS | class <-> level <-> index thresholds agree |
| `water_availability_in_unit_interval` | weather | PASS | seasonal water availability within [0, 1] |
| `irrigation_fields_valid` | irrigation | PASS | 65.1% irrigated; types ['CANAL', 'DRIP_SPRINKLER', 'NONE', 'OPEN_WELL', 'TANK', 'TUBEWELL'] |
| `five_season_completeness[crop_history]` | completeness | PASS | 25000 rows = 5000 x 5 |
| `five_season_completeness[seasonal_ndvi]` | completeness | PASS | 25000 rows = 5000 x 5 |
| `five_season_completeness[weather_seasonal]` | completeness | PASS | 25000 rows = 5000 x 5 |
| `raw_missing_only_in_documented_columns` | missing | PASS | undocumented nulls: none |
| `structural_nulls_match_fallow_and_cloud_gaps` | missing | PASS | 2083 fallow seasons; vigour null 2097 |
| `raw_missing_rates_within_limits` | missing | PASS | NDVI 0.06% (limit 5%), rainfall 1.01% |
| `no_missing_values[interim]` | missing | PASS | {'agri_indicators': 0, 'weather_drought_indicators': 0} |
| `no_missing_values[processed]` | missing | PASS | {'model_features': 0} |
| `no_infinite_numeric_values` | missing | PASS | 0 infinite values |
| `imputation_counts_match_raw_gaps` | missing | PASS | 14 NDVI and 252 rainfall season values imputed |
| `agricultural_ranges_realistic` | agronomy | PASS | area [0.2, 25.0] ha; durations within crop ranges; sowing months valid; rainfed Rabi parcels grow only rainfed-capable crops |
| `crop_seasons_do_not_overlap` | agronomy | PASS | 0 seasons sown before the previous crop was harvested |
| `market_access_ranges_valid` | agronomy | PASS | market distance [0.72, 80.0] km |
| `loan_fields_valid` | agronomy | PASS | ratio within [0.3, 1.8]; positive amounts |
| `seasonal_and_aggregate_indicators_consistent` | consistency | PASS | 5-season NDVI/vigour/drought/fallow/water aggregates recomputed from seasonal rows |
| `target_is_binary` | target | PASS | values [0, 1] |
| `target_prevalence_near_config` | target | PASS | prevalence 0.1752 (config 0.18, tolerance +/-0.020) |
| `target_matches_label_definition` | target | PASS | target == (max DPD >= 90) OR restructured |
| `no_outcome_columns_in_features` | leakage | PASS | 64 features; excluded ['max_days_past_due', 'restructured_flag', 'target_high_risk', 'sanction_season_id'] |
| `features_documented_as_trainable` | leakage | PASS | undocumented/non-trainable: none |
| `no_feature_highly_correlated_with_target` | leakage | PASS | max /corr/ 0.314 (water_availability_index); limit 0.628 |
| `no_single_feature_separates_target` | leakage | PASS | max univariate AUC 0.725 (ndvi_mean_5s); limit 0.819 |
| `no_protected_or_personal_attributes` | fairness | PASS | matches: none (no personal, demographic or borrower identity fields) |
| `location_identifiers_excluded_from_features` | fairness | PASS | geo identifiers in features: [] |
| `reproducible_with_same_seed` | reproducibility | PASS | all tables identical for seed 42 |
| `different_seed_changes_data` | reproducibility | PASS | seed 43 produces different data |
