# Model Evaluation Report – SARJAN 2.0 Phase 3

> **Synthetic data, proxy labels.** Every number here comes from the Phase 2 synthetic pilot (5,000 parcels). The NDVI inputs are simulated proxies, not satellite observations. Nothing here measures real-world creditworthiness. The model provides decision support; it does not make lending decisions.

This report records model `3.0.0-xgboost-f101f302`. Section B is copied verbatim from the report the training pipeline generates (`models/<version>/evaluation/evaluation_report.md`). Re-running `python -m app.training` writes a fresh copy there.

## A. Summary and honest interpretation

| | XGBoost (selected) | LightGBM |
|---|---|---|
| Validation ROC-AUC (used for selection) | **0.776** | 0.772 |
| **Test ROC-AUC (4 held-out districts)** | **0.703** | 0.699 |
| Test PR-AUC (prevalence 0.182) | 0.381 | 0.373 |
| Test F1 at the training-OOF threshold | 0.428 (t = 0.18) | 0.429 (t = 0.22) |

**Target AUC ≥ 0.75: not met on the district-held-out test set (0.703).** The split was not changed, and nothing was tuned against test. The test districts were scored exactly once. These were the findings:

1. **The test districts are near their own ceiling.** The Phase 2 generator knows each parcel's true observable-feature risk score. That score, a ceiling no model trained on the exported features can beat, reaches only **0.745** AUC on these four districts. The full generating probability, which also includes unobservable latent factors, reaches 0.754. The model's 0.703 recovers about 83% of the lift above chance that is possible here (0.203 of 0.245). The Phase 2 reference of 0.767 came from the generator's own score on the whole pilot. It is not a guaranteed result for one particular held-out district split.
2. **District-level shocks cannot be learned.** Each district-season has an outcome shock that does not appear in any feature. Across districts, average risk shifts in ways the features don't reflect. For example, RJT has a mean prediction of 0.176 but an observed rate of 0.119; ANR has 0.110 against 0.175. Ranking within each district is fairly even (0.69–0.74), but pooling the districts lowers the overall AUC.
3. **The result depends on which districts are held out.** Across 10 alternative district splits (used only for reporting), test AUC averaged **0.736 ± 0.038**, ranging from 0.673 to 0.796. The fixed seed-2026 test set sits at the hard end of that range, and the validation districts at the easy end (0.776, ceiling 0.799).
4. **There is no sign of leakage or overfitting.** CV tuning picked the most regularised settings in the grid (XGBoost depth 2, 250 trees, learning rate 0.03). Train-district out-of-fold AUC (0.715) is close to test AUC. All 9 leakage checks pass, and no single feature exceeds 0.71 AUC on its own.
5. **Calibration is acceptable on test** (Brier 0.134 vs 0.149 no-skill, ECE 0.047, slope 0.88). Validation probabilities are too low (observed rate 0.267 vs mean prediction 0.194) because validation districts have higher prevalence. Probabilities should not be read as calibrated default rates for new regions.

**What would improve it (Phase 4 or later):** more districts per split, or grouped cross-validated test reporting; re-estimating the district shock from new seasons; real labelled data in place of synthetic proxies.

## B. Generated evaluation report

## District split

| Split | Districts | Parcels | Positives | Prevalence |
|---|---|---|---|---|
| train | 13: BGM, BRY, BTI, GNT, HSR, IDR, KNL, MRT, PBD, PRN, TNJ, VDS, YTL | 3110 | 450 | 0.145 |
| validation | 4: ATP, LDH, RCR, WGL | 1009 | 269 | 0.267 |
| test | 4: ANR, MSN, RJT, SGN | 881 | 160 | 0.182 |

Split seed 2026. Seeded permutation of sorted district codes; first n_test -> test, next n_validation -> validation, rest -> train. No district appears in two splits.

## Metrics (threshold = F1-optimal on training out-of-fold predictions)

| Model · split | n | Prevalence | ROC-AUC | PR-AUC | Accuracy | Precision | Recall | F1 | TN/FP/FN/TP | Brier | ECE | Cal. slope |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| xgboost · CV OOF (train districts) (t=0.18) | 3110 | 0.145 | 0.715 | 0.317 | 0.747 | 0.295 | 0.538 | 0.381 | 2081/579/208/242 | 0.113 | 0.021 | 0.77 |
| xgboost · Validation (t=0.18) | 1009 | 0.267 | 0.776 | 0.550 | 0.707 | 0.468 | 0.736 | 0.572 | 515/225/71/198 | 0.167 | 0.073 | 1.17 |
| xgboost · Test (t=0.18) | 881 | 0.182 | 0.703 | 0.381 | 0.717 | 0.338 | 0.581 | 0.428 | 539/182/67/93 | 0.134 | 0.047 | 0.88 |
| lightgbm · CV OOF (train districts) (t=0.22) | 3110 | 0.145 | 0.714 | 0.315 | 0.787 | 0.329 | 0.453 | 0.381 | 2244/416/246/204 | 0.114 | 0.024 | 0.77 |
| lightgbm · Validation (t=0.22) | 1009 | 0.267 | 0.772 | 0.547 | 0.722 | 0.482 | 0.613 | 0.540 | 563/177/104/165 | 0.168 | 0.076 | 1.16 |
| lightgbm · Test (t=0.22) | 881 | 0.182 | 0.699 | 0.373 | 0.780 | 0.406 | 0.456 | 0.429 | 614/107/87/73 | 0.136 | 0.044 | 0.85 |

Calibration slope ≈ 1 and ECE ≈ 0 indicate good calibration; Brier is compared with the no-skill value prevalence × (1 − prevalence).

## Model selection

Rule: Highest validation-district ROC-AUC (tie-break: PR-AUC). Test districts are not consulted.

| Model | Validation ROC-AUC | Validation PR-AUC |
|---|---|---|
| xgboost | 0.776 | 0.550 |
| lightgbm | 0.772 | 0.547 |

**Selected: xgboost**

## Tuned hyper-parameters (district-grouped CV on training districts)

- **xgboost**: {'max_depth': 2, 'learning_rate': 0.03, 'n_estimators': 250} – mean fold AUC 0.736 (± 0.0366), 4 folds over districts [['BGM', 'GNT', 'PBD'], ['BTI', 'KNL', 'MRT'], ['HSR', 'PRN', 'TNJ', 'YTL'], ['BRY', 'IDR', 'VDS']]
- **lightgbm**: {'num_leaves': 4, 'learning_rate': 0.03, 'n_estimators': 250} – mean fold AUC 0.7351 (± 0.0311), 4 folds over districts [['BGM', 'GNT', 'PBD'], ['BTI', 'KNL', 'MRT'], ['HSR', 'PRN', 'TNJ', 'YTL'], ['BRY', 'IDR', 'VDS']]

## Test districts – selected model

| District | Parcels | Prevalence | Mean p | ROC-AUC |
|---|---|---|---|---|
| ANR | 229 | 0.175 | 0.110 | 0.688 |
| MSN | 189 | 0.191 | 0.150 | 0.714 |
| RJT | 236 | 0.119 | 0.176 | 0.736 |
| SGN | 227 | 0.247 | 0.210 | 0.708 |

## Split-sensitivity analysis (reporting only)

Test ROC-AUC over 10 alternative district splits (fixed tuned hyper-parameters, train+validation districts used for fitting). Not used for any decision.

| Model | Mean | Std | Min | Max |
|---|---|---|---|---|
| xgboost | 0.736 | 0.038 | 0.673 | 0.796 |
| lightgbm | 0.736 | 0.038 | 0.671 | 0.794 |

## Achievable-ceiling reference (synthetic-data diagnostic)

AUC of the generator's observable-feature risk score (practical ceiling for models on the exported features) and of the true generating probability (also includes unobservable latent factors and the outcome-season shock). Diagnostic only.

| Split | Selected model ROC-AUC | Generator observable-score AUC | Generator true-probability AUC |
|---|---|---|---|
| train (CV OOF) | 0.715 | 0.744 | 0.782 |
| validation | 0.776 | 0.799 | 0.810 |
| test | 0.703 | 0.745 | 0.754 |

## Calibration – selected model, test districts

| Bin | Count | Mean predicted | Observed rate |
|---|---|---|---|
| 1 | 89 | 0.039 | 0.045 |
| 2 | 88 | 0.059 | 0.102 |
| 3 | 88 | 0.076 | 0.091 |
| 4 | 88 | 0.091 | 0.171 |
| 5 | 88 | 0.108 | 0.159 |
| 6 | 88 | 0.131 | 0.091 |
| 7 | 88 | 0.165 | 0.102 |
| 8 | 88 | 0.210 | 0.204 |
| 9 | 88 | 0.282 | 0.420 |
| 10 | 88 | 0.460 | 0.432 |

## Global SHAP importance (mean |SHAP|, test districts, top 15)

| Feature | Mean abs SHAP (log-odds) |
|---|---|
| `vigour_mean_5s` | 0.3551 |
| `loan_to_sof_ratio` | 0.2370 |
| `tmax_anomaly_std_c` | 0.2011 |
| `market_access_index` | 0.1689 |
| `vigour_min_5s` | 0.1390 |
| `irrigation_reliability` | 0.1364 |
| `distance_to_market_km` | 0.1358 |
| `drought_index_mean` | 0.1040 |
| `water_availability_index` | 0.0875 |
| `rainfall_dev_mean_pct` | 0.0668 |
| `vigour_trend_slope` | 0.0605 |
| `rainfall_dev_min_pct` | 0.0449 |
| `ndvi_trend_slope` | 0.0440 |
| `irrigated_area_fraction` | 0.0435 |
| `ndvi_seasonal_std_5s` | 0.0409 |

## Leakage checks

| Check | Result | Detail |
|---|---|---|
| `no_forbidden_columns_in_features` | PASS | forbidden present: [] |
| `excluded_features_not_used` | PASS | excluded: ['annual_rainfall_normal_mm', 'farm_area_ha', 'loan_amount_inr', 'ndvi_imputed_seasons', 'parcel_id', 'rainfall_imputed_seasons', 'target_high_risk'] |
| `features_documented_as_trainable_in_phase2_dictionary` | PASS | violations: [] |
| `every_feature_available_at_prediction_point` | PASS | undeclared: [] |
| `no_undeclared_district_constant_features` | PASS | undeclared district-constant features: []; declared regional observations: ['drought_exposure_seasons', 'drought_index_max', 'drought_index_mean', 'severe_drought_seasons'] |
| `district_sets_disjoint_and_complete` | PASS | train 13, validation 4, test 4 districts |
| `each_district_in_exactly_one_split` | PASS | no district spans two splits |
| `parcels_disjoint_across_splits` | PASS | 5000 parcels each in one split |
| `no_single_feature_near_perfect_on_training` | PASS | max univariate training AUC 0.706 (vigour_mean_5s); limit 0.8 |

## Excluded features

- `parcel_id` – identifier
- `target_high_risk` – target
- `farm_area_ha` – landholding size: no direct effect in label generation and correlates with socio-economic status; kept only for the separate fairness assessment
- `loan_amount_inr` – absolute amount scales with landholding size (fairness proxy); leverage is represented by loan_to_sof_ratio and loan_amount_per_ha
- `annual_rainfall_normal_mm` – constant within each district (a district identifier proxy); would not generalise to unseen districts
- `ndvi_imputed_seasons` – data-quality artefact (cloud-gap count), not an agronomic risk factor
- `rainfall_imputed_seasons` – data-quality artefact (rain-gauge gap count), not an agronomic risk factor
