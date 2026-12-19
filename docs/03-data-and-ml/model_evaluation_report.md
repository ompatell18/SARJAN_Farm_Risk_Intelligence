# Model Evaluation & Comparison – `3.0.0-xgboost-313e2c47`

> Trained exclusively on SYNTHETIC data with PROXY outcome labels (Phase 2 generator). NDVI inputs are simulated satellite proxies, not Sentinel-2 observations. Scores do not establish real-world borrower creditworthiness and are decision-support information only, not an automated lending decision.

Trained 2026-12-19T13:26:47Z on dataset `pilot` (model_features SHA-256 `313e2c4782c2fba5…`).

**Prediction point:** Loan sanction review: after the five history seasons (Kharif 2021 - Kharif 2023) are observed and the proposed loan terms are known, before the financed Rabi 2023-24 season begins.

**Target:** target_high_risk = 1 when the synthetic loan became >= 90 days past due or was restructured within 12 months of sanction; 0 otherwise.

## Headline metric

The headline generalisation KPI is the **mean test ROC-AUC across multiple district held-out splits**. A single district split is a noisy estimator (σ ≈ 0.04, range typically 0.67–0.80 across seeds) because only four districts land in the test set; averaging across many splits is the stable estimate of how the model generalises to unseen districts. The single fixed-seed split below is reported as a secondary point estimate. The achievable ceiling on this synthetic data (generator's own observable-feature AUC) is ~0.74–0.80 depending on the split (see §Achievable-ceiling reference).

- **Selected model (xgboost) – mean test ROC-AUC across 10 district splits: 0.800** (σ 0.037, range 0.739–0.863).
- Fixed-seed split (secondary): test ROC-AUC 0.751.

## District split

| Split | Districts | Parcels | Positives | Prevalence |
|---|---|---|---|---|
| train | 13: BGM, BRY, BTI, GNT, HSR, IDR, KNL, MRT, PBD, PRN, TNJ, VDS, YTL | 3110 | 422 | 0.136 |
| validation | 4: ATP, LDH, RCR, WGL | 1009 | 284 | 0.281 |
| test | 4: ANR, MSN, RJT, SGN | 881 | 170 | 0.193 |

Split seed 2026. Seeded permutation of sorted district codes; first n_test -> test, next n_validation -> validation, rest -> train. No district appears in two splits.

## Metrics (threshold = F1-optimal on training out-of-fold predictions)

| Model · split | n | Prevalence | ROC-AUC | PR-AUC | Accuracy | Precision | Recall | F1 | TN/FP/FN/TP | Brier | ECE | Cal. slope |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| xgboost · CV OOF (train districts) (t=0.22) | 3110 | 0.136 | 0.800 | 0.406 | 0.831 | 0.410 | 0.559 | 0.473 | 2348/340/186/236 | 0.097 | 0.014 | 0.95 |
| xgboost · Validation (t=0.22) | 1009 | 0.281 | 0.823 | 0.641 | 0.759 | 0.552 | 0.771 | 0.643 | 547/178/65/219 | 0.153 | 0.063 | 1.13 |
| xgboost · Test (t=0.22) | 881 | 0.193 | 0.751 | 0.464 | 0.751 | 0.402 | 0.594 | 0.480 | 561/150/69/101 | 0.132 | 0.022 | 0.90 |
| lightgbm · CV OOF (train districts) (t=0.23) | 3110 | 0.136 | 0.804 | 0.420 | 0.836 | 0.420 | 0.543 | 0.474 | 2372/316/193/229 | 0.096 | 0.013 | 0.94 |
| lightgbm · Validation (t=0.23) | 1009 | 0.281 | 0.822 | 0.641 | 0.756 | 0.549 | 0.747 | 0.633 | 551/174/72/212 | 0.153 | 0.056 | 1.11 |
| lightgbm · Test (t=0.23) | 881 | 0.193 | 0.756 | 0.463 | 0.775 | 0.439 | 0.588 | 0.502 | 583/128/70/100 | 0.131 | 0.031 | 0.90 |

Calibration slope ≈ 1 and ECE ≈ 0 indicate good calibration; Brier is compared with the no-skill value prevalence × (1 − prevalence).

## Model selection

Rule: Highest validation-district ROC-AUC (tie-break: PR-AUC). Test districts are not consulted.

| Model | Validation ROC-AUC | Validation PR-AUC |
|---|---|---|
| xgboost | 0.823 | 0.641 |
| lightgbm | 0.822 | 0.641 |

**Selected: xgboost**

## Tuned hyper-parameters (district-grouped CV on training districts)

- **xgboost**: {'max_depth': 3, 'learning_rate': 0.02, 'n_estimators': 300, 'min_child_weight': 15} – mean fold AUC 0.8046 (± 0.0308), 4 folds over districts [['BGM', 'GNT', 'PBD'], ['BTI', 'KNL', 'MRT'], ['HSR', 'PRN', 'TNJ', 'YTL'], ['BRY', 'IDR', 'VDS']]
- **lightgbm**: {'num_leaves': 4, 'learning_rate': 0.03, 'n_estimators': 300, 'min_child_samples': 30} – mean fold AUC 0.8093 (± 0.0327), 4 folds over districts [['BGM', 'GNT', 'PBD'], ['BTI', 'KNL', 'MRT'], ['HSR', 'PRN', 'TNJ', 'YTL'], ['BRY', 'IDR', 'VDS']]

## Test districts – selected model

| District | Parcels | Prevalence | Mean p | ROC-AUC |
|---|---|---|---|---|
| ANR | 229 | 0.175 | 0.144 | 0.775 |
| MSN | 189 | 0.212 | 0.178 | 0.741 |
| RJT | 236 | 0.131 | 0.199 | 0.765 |
| SGN | 227 | 0.260 | 0.203 | 0.758 |

## Split-sensitivity analysis (reporting only)

Test ROC-AUC over 10 alternative district splits (fixed tuned hyper-parameters, train+validation districts used for fitting). Not used for any decision.

| Model | Mean | Std | Min | Max |
|---|---|---|---|---|
| xgboost | 0.800 | 0.037 | 0.739 | 0.863 |
| lightgbm | 0.800 | 0.038 | 0.734 | 0.864 |

## Achievable-ceiling reference (synthetic-data diagnostic)

AUC of the generator's observable-feature risk score (practical ceiling for models on the exported features) and of the true generating probability (also includes unobservable latent factors and the outcome-season shock). Diagnostic only.

| Split | Selected model ROC-AUC | Generator observable-score AUC | Generator true-probability AUC |
|---|---|---|---|
| train (CV OOF) | 0.800 | 0.826 | 0.835 |
| validation | 0.823 | 0.843 | 0.848 |
| test | 0.751 | 0.783 | 0.786 |

## Calibration – selected model, test districts

| Bin | Count | Mean predicted | Observed rate |
|---|---|---|---|
| 1 | 89 | 0.028 | 0.045 |
| 2 | 88 | 0.050 | 0.080 |
| 3 | 88 | 0.067 | 0.102 |
| 4 | 88 | 0.085 | 0.102 |
| 5 | 88 | 0.108 | 0.091 |
| 6 | 88 | 0.138 | 0.159 |
| 7 | 88 | 0.181 | 0.171 |
| 8 | 88 | 0.248 | 0.239 |
| 9 | 88 | 0.351 | 0.398 |
| 10 | 88 | 0.559 | 0.545 |

## Global SHAP importance (mean |SHAP|, test districts, top 15)

| Feature | Mean abs SHAP (log-odds) |
|---|---|
| `vigour_mean_5s` | 0.3365 |
| `loan_to_sof_ratio` | 0.3182 |
| `irrigation_reliability` | 0.2199 |
| `market_access_index` | 0.1879 |
| `distance_to_market_km` | 0.1876 |
| `vigour_min_5s` | 0.1871 |
| `tmax_anomaly_std_c` | 0.1444 |
| `rainfall_dev_min_pct` | 0.1259 |
| `vigour_trend_slope` | 0.1124 |
| `water_availability_index` | 0.1118 |
| `ndvi_intra_season_std_mean` | 0.1074 |
| `ndvi_mean_5s` | 0.1073 |
| `drought_exposure_seasons` | 0.1033 |
| `vigour_std_5s` | 0.0863 |
| `loan_amount_per_ha` | 0.0805 |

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
| `no_single_feature_near_perfect_on_training` | PASS | max univariate training AUC 0.728 (vigour_mean_5s); limit 0.8 |

## Excluded features

- `parcel_id` – identifier
- `target_high_risk` – target
- `farm_area_ha` – landholding size: no direct effect in label generation and correlates with socio-economic status; kept only for the separate fairness assessment
- `loan_amount_inr` – absolute amount scales with landholding size (fairness proxy); leverage is represented by loan_to_sof_ratio and loan_amount_per_ha
- `annual_rainfall_normal_mm` – constant within each district (a district identifier proxy); would not generalise to unseen districts
- `ndvi_imputed_seasons` – data-quality artefact (cloud-gap count), not an agronomic risk factor
- `rainfall_imputed_seasons` – data-quality artefact (rain-gauge gap count), not an agronomic risk factor
