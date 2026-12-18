# Model Training Methodology – SARJAN 2.0 Phase 3

> **Synthetic data, proxy labels.** The model is trained only on the Phase 2 synthetic pilot. NDVI features are simulated proxies, not satellite observations. Outputs are decision support for a human reviewer. They are not an automated approve/reject decision and do not measure real-world creditworthiness.

Model version: `3.0.0-xgboost-f101f302`. The version format is `<prefix>-<algorithm>-<first 8 hex chars of the dataset hash>`.
Code: `services/ai-geo-engine/app/training/`. The feature contract is in `app/scoring/feature_contract.py`.

## 1. Target and prediction point

- **Target:** `target_high_risk = 1` when the synthetic crop loan reached at least 90 days past due, or was restructured, within 12 months of sanction. Otherwise 0. Pilot prevalence is 17.6%.
- **Prediction point: loan sanction review.** By then the five history seasons (Kharif 2021 to Kharif 2023) have been observed and the proposed loan terms are known. The financed season (Rabi 2023-24) has not started.
- Every model feature has a declared availability in `feature_contract.py`: `HISTORY` (five history seasons), `STATIC` (parcel attributes), or `SANCTION` (proposed loan terms). The leakage checks fail if any feature lacks one.

## 2. Features (59 = 34 numeric + 25 one-hot)

| Group | Features |
|---|---|
| Irrigation and water | `irrigation_available`, `irrigation_reliability`, `irrigated_area_fraction`, `water_availability_index`, `irrigation_type` (one-hot) |
| Market access | `distance_to_market_km`, `distance_to_paved_road_km`, `road_access_index`, `market_access_index`, `road_type` (one-hot) |
| Synthetic NDVI | `ndvi_mean_5s`, `ndvi_min_5s`, `ndvi_max_5s`, `ndvi_seasonal_std_5s`, `ndvi_intra_season_std_mean`, `ndvi_trend_slope` |
| Crop vigour and history | `vigour_mean_5s`, `vigour_min_5s`, `vigour_std_5s`, `vigour_trend_slope`, `poor_vigour_seasons`, `cropped_seasons`, `fallow_seasons`, `crop_diversity_count`, `primary_crop` (one-hot) |
| Weather | `rainfall_dev_mean_pct`, `rainfall_dev_std_pct`, `rainfall_dev_min_pct`, `tmax_mean_c`, `tmax_anomaly_std_c`, `heat_stress_days_mean` |
| Drought (regional) | `drought_index_mean`, `drought_index_max`, `drought_exposure_seasons`, `severe_drought_seasons` |
| Proposed loan terms | `loan_to_sof_ratio`, `loan_amount_per_ha` |
| Soil | `soil_type` (one-hot) |

**Regional features.** The four drought features are identical for every parcel in a district, by Phase 2 design. They are time-varying district observations, like a published drought bulletin, not fixed identifiers. They are declared as regional, which exempts them from the district-constant proxy check.

### Loan-feature review

Loan terms are fixed when the loan is sanctioned, so they are available at the prediction point. The review decided:

- **Kept: `loan_to_sof_ratio` and `loan_amount_per_ha`.** These measure leverage against the scale of finance and per hectare. They describe how much the borrower is asking for, not who the borrower is.
- **Excluded: `loan_amount_inr`.** The absolute amount scales with farm size, so it would act as a landholding proxy. It adds nothing that the two ratios don't already capture.
- **Not present in the model features:** repayment, days past due (DPD), restructuring and anything else after sanction. These are outcome data, and the leakage checks block them.

### Other excluded columns

| Column | Reason |
|---|---|
| `parcel_id`, district, state, village, coordinates | Identifiers or location. The model must generalise to unseen districts |
| `farm_area_ha` | Landholding size: it has no direct effect on the generated labels and it correlates with socio-economic status. Used only for the fairness assessment |
| `annual_rainfall_normal_mm` | Constant within each district, so it acts as a district identifier |
| `ndvi_imputed_seasons`, `rainfall_imputed_seasons` | Data-quality artefacts (gap counts), not agronomic factors |
| Outcome season (Rabi 2023-24) data, DPD, restructuring, `target_high_risk` | Only known after the prediction point |

## 3. Data integrity

`load_training_data`:

- requires `manifest.json` to have `synthetic: true`;
- recomputes the SHA-256 of `processed/model_features.parquet` and rejects any mismatch with the manifest;
- checks that every contract column is present and that no value is NaN.

The dataset reference (name, manifest hash, file hash) is stored in the artifact metadata.

## 4. District-based split (no random split)

The 21 district codes are sorted, then shuffled with a seeded permutation (seed 2026). The first 4 go to test, the next 4 to validation, and the remaining 13 to train.

| Split | Districts | Parcels | Positives | Prevalence |
|---|---|---|---|---|
| Train | BGM, BRY, BTI, GNT, HSR, IDR, KNL, MRT, PBD, PRN, TNJ, VDS, YTL | 3,110 | 450 | 0.145 |
| Validation | ATP, LDH, RCR, WGL | 1,009 | 269 | 0.267 |
| Test | ANR, MSN, RJT, SGN | 881 | 160 | 0.182 |

## 5. Training procedure (training districts only)

1. **Hyper-parameter search.** A grid search with 4-fold `GroupKFold` grouped by district, run on the 13 training districts and scored by mean fold ROC-AUC.
   - XGBoost grid: `max_depth` {2, 3, 4} × `learning_rate` {0.03, 0.06} × `n_estimators` {250, 500}.
   - LightGBM grid: `num_leaves` {4, 8, 16} × the same learning rates and tree counts.
   - Fixed regularisation: subsample 0.8, colsample 0.8, min child weight 5 (XGBoost) / min child samples 30 (LightGBM), L2 penalty 2.
   - Both models chose the most regularised settings (XGBoost: depth 2, learning rate 0.03, 250 trees). The grid was not widened afterwards.
2. **Classification threshold.** Chosen to maximise F1 on the out-of-fold predictions from that CV (grid 0.05 to 0.80). XGBoost got 0.18, LightGBM 0.22. Validation and test data are not used.
3. **Refit.** Each model is refitted on all training districts with the tuned parameters.
4. **Preprocessing.** One-hot encoding uses a fixed category list from the contract. Tree models need no scaling or imputation. Nothing is fitted on validation or test data.
5. **Model selection.** Highest validation ROC-AUC, with PR-AUC as the tie-break. XGBoost scored 0.776 and LightGBM 0.772, so XGBoost was selected.
6. **Test.** Both models are scored once on the test districts and the result is reported. No later choice depends on it.

**Diagnostics, reported only and never used for a decision:**
- Test AUC over 10 alternative district splits.
- AUC of the generator's own observable risk score on each split. This needs regenerating the dataset from the manifest config, with the content hash verified.

## 6. Leakage checks (all must pass, or training exits with code 2)

`no_forbidden_columns_in_features`, `excluded_features_not_used`, `features_documented_as_trainable_in_phase2_dictionary`, `every_feature_available_at_prediction_point`, `no_undeclared_district_constant_features`, `district_sets_disjoint_and_complete`, `each_district_in_exactly_one_split`, `parcels_disjoint_across_splits`, `no_single_feature_near_perfect_on_training` (maximum univariate training AUC 0.706 against a limit of 0.80).

## 7. Artifacts

Training writes to `MODEL_ARTIFACTS_DIR` (default `services/ai-geo-engine/models/`, which is gitignored) under `<version>/`:

| File | Content |
|---|---|
| `model.json` / `model.txt` | Native XGBoost or LightGBM model (no pickle) |
| `metadata.json` | Version, algorithm, timestamp, dataset hashes, feature names and order, availability, hyper-parameters, threshold, risk bands, split, all metrics, leakage checks, SHAP summary, reason reference statistics, library versions, self-test row |
| `feature_columns.json`, `training_config.json`, `metrics.json` | Feature order, run configuration, metrics |
| `evaluation/` | `evaluation_report.md`, `fairness_report.{md,json}`, `test_predictions.csv` |

The `models/LATEST` file names the active version. `MODEL_VERSION` pins a specific version.

**Loading.** At app startup the service checks, in order:
1. the schema version;
2. that the feature list matches the contract exactly;
3. that the directory name matches the version;
4. that the native model file loads;
5. a self-test: one stored row must reproduce its recorded probability within 1e-5.

If any check fails, the API still starts. `/risk/health` then reports `unavailable`, and the risk endpoints return 503. **The app never trains at startup.**

## 8. Regenerating

```bash
cd services/ai-geo-engine
python -m app.datasets.synthetic --n-parcels 5000 --seed 42 --name pilot   # Phase 2 pilot (if absent)
python -m app.training                    # full run, about 1.5 min
python -m app.training --fast --sensitivity-splits 0   # quick smoke run
```

Training is deterministic for fixed seeds and library versions.

## 9. Limitations

- Synthetic data with proxy labels. The relationships come from the generator's assumptions, not observed farm outcomes.
- Only 4 test districts. District-level outcome shocks dominate the variance between splits.
- Probabilities are not calibrated for regions whose prevalence differs from the training districts.
- Landholding fairness is assessed separately; see `fairness_assessment_report.md`.
