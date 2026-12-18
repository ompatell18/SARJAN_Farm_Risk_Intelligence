# Fairness Assessment Report – Landholding-Size Bands (SARJAN 2.0 Phase 3)

> **Synthetic data, proxy labels.** Landholding size is an analysis grouping, **not a protected attribute**. This report makes **no legal or regulatory fairness claim**, and no sensitive attribute is inferred. The model does not use `farm_area_ha` or `loan_amount_inr` as features (see `model_training_methodology.md`).

## How it is computed

- Code: `app/training/fairness.py`. It runs after training and is kept separate from the prediction path. The `/risk/predict` endpoints never compute or use landholding bands.
- Bands follow Agricultural Census size classes, using synthetic `farm_area_ha`: Marginal < 1 ha, Small 1–2, Semi-medium 2–4, Medium 4–10, Large ≥ 10.
- Metrics per band: parcels, positives, prevalence, mean predicted probability, ROC-AUC, precision, recall, FPR, FNR, selection rate, and the share of parcels in the High band.
  - "Selection rate" means the share of parcels flagged at or above the classification threshold (0.18). Being flagged sends a parcel to a reviewer; it is not an approve/reject decision.
- Sample-size rules:
  - Groups under 30 parcels are excluded from disparity comparisons.
  - ROC-AUC requires at least 50 parcels and at least 10 parcels in each class.
  - Each rate requires a denominator of at least 10. For example, recall and FNR need at least 10 positives.
- Flags are informational heuristics. A flag is raised when the selection-rate ratio is below 0.8 or when FPR or FNR differ by more than 0.10.
- Primary assessment: the 4 test districts (881 parcels).
- Secondary assessment: all held-out districts (validation plus test, 1,890 parcels). This gives larger groups, but the validation districts were also used to select the model.

## Findings (model `3.0.0-xgboost-f101f302`)

- **Test districts:**
  - ROC-AUC ranges from 0.63 (Semi-medium) to 0.79 (Medium).
  - Selection rate rises with landholding, from 0.25 (Marginal) to 0.55 (Large, n = 33). Observed prevalence also rises in this test sample (0.17 to 0.27), and the model never sees landholding directly. The gap mostly reflects where the parcels are. 24 of the 33 Large parcels are in SGN, the test district with the highest prevalence (0.247) and the highest mean prediction (0.210), while Marginal parcels are concentrated in ANR and MSN. Mean `loan_to_sof_ratio` is also slightly higher for Large parcels (0.95 vs 0.85 for Marginal).
  - The FNR gap between Small and Medium is 0.25.
  - The Large group has only 9 positives, so its recall and FNR are excluded from comparisons.
- **All held-out districts:** the groups are much closer. ROC-AUC is 0.750–0.755 for the four groups with enough data, FPR spread is 0.06, and the selection-rate ratio is 0.73 (Semi-medium vs Large).
- **Interpretation:** the test-district gaps are mostly small-sample noise mixed with district effects, since each band is concentrated in different districts. They are not a stable pattern. Monitor them with real data before drawing any conclusion.

## Limitations

- Synthetic data and labels only. A real portfolio could behave differently.
- Few districts are held out, so landholding effects and district effects are confounded.
- Landholding is one analysis dimension. Other groupings (state, crop, irrigation) are not assessed here.
- Disparity metrics depend on the chosen threshold and risk bands. Both are configurable and are not policy.

## Generated report (verbatim)

Evaluated on: **test districts** · classification threshold 0.18 · High band at p >= 0.3

Synthetic landholding-size band from farm_area_ha (not a model feature; not a protected attribute).

| Band | Parcels | Positives | Prevalence | Mean p | ROC-AUC | Precision | Recall | FPR | FNR | Selection rate | High-band rate |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Overall** | 881 | 160 | 0.182 | 0.162 | 0.703 | 0.338 | 0.581 | 0.252 | 0.419 | 0.312 | 0.134 |
| Marginal (<1 ha) | 173 | 29 | 0.168 | 0.138 | 0.726 | 0.386 | 0.586 | 0.188 | 0.414 | 0.254 | 0.098 |
| Small (1-2 ha) | 269 | 39 | 0.145 | 0.153 | 0.660 | 0.240 | 0.462 | 0.248 | 0.538 | 0.279 | 0.141 |
| Semi-medium (2-4 ha) | 248 | 48 | 0.194 | 0.166 | 0.631 | 0.296 | 0.500 | 0.285 | 0.500 | 0.327 | 0.121 |
| Medium (4-10 ha) | 158 | 35 | 0.222 | 0.179 | 0.792 | 0.439 | 0.714 | 0.260 | 0.286 | 0.361 | 0.146 |
| Large (>=10 ha) | 33 | 9 | 0.273 | 0.246 | n/a | 0.500 | 1.000 | 0.375 | 0.000 | 0.545 | 0.303 |

⚠ = fewer than 30 parcels; excluded from disparity comparisons. Rates with a denominator below 10 are also excluded (see group notes).

## Disparities

| Metric | Lowest group | Value | Highest group | Value | Difference | Ratio |
|---|---|---|---|---|---|---|
| selection_rate | Marginal (<1 ha) | 0.254 | Large (>=10 ha) | 0.545 | 0.291 | 0.466 |
| false_positive_rate | Marginal (<1 ha) | 0.188 | Large (>=10 ha) | 0.375 | 0.188 | 0.500 |
| false_negative_rate | Medium (4-10 ha) | 0.286 | Small (1-2 ha) | 0.538 | 0.253 | 0.530 |
| precision | Small (1-2 ha) | 0.240 | Large (>=10 ha) | 0.500 | 0.260 | 0.480 |
| recall | Small (1-2 ha) | 0.462 | Medium (4-10 ha) | 0.714 | 0.253 | 0.646 |
| roc_auc | Semi-medium (2-4 ha) | 0.631 | Medium (4-10 ha) | 0.792 | 0.161 | 0.797 |
| prevalence | Small (1-2 ha) | 0.145 | Large (>=10 ha) | 0.273 | 0.128 | 0.532 |
| mean_predicted_probability | Marginal (<1 ha) | 0.138 | Large (>=10 ha) | 0.246 | 0.108 | 0.561 |

## Flags

- Selection-rate ratio 0.47 < 0.80 between Marginal (<1 ha) and Large (>=10 ha) (informational four-fifths heuristic; prevalence also differs by group)
- False Positive Rate differs by 0.19 between Marginal (<1 ha) and Large (>=10 ha)
- False Negative Rate differs by 0.25 between Medium (4-10 ha) and Small (1-2 ha)

## Group notes

- **Large (>=10 ha)**: ROC-AUC not reported: needs >= 50 parcels and >= 10 of each class (has 33 parcels, 9 positive)
- **Large (>=10 ha)**: Denominator below 10 for recall, false_negative_rate: those rates are shown but excluded from disparity comparisons

## Limitations

- Synthetic data and proxy labels: results describe this model on generated data only.
- Landholding size is used as an analysis grouping, not as a protected attribute; this analysis does not establish legal or regulatory fairness and no sensitive attributes are inferred.
- Held-out test set covers only a few districts; group results mix landholding and district effects (district outcome shocks differ).
- Groups under 30 parcels are reported but excluded from disparity comparisons; ROC-AUC needs >= 50 parcels and >= 10 per class; individual rates need a denominator >= 10 (e.g. recall/FNR need >= 10 positives).
- Differences in selection rate partly reflect different observed prevalence across groups.

# Secondary assessment – all held-out districts (larger groups; validation districts were used for model selection)



Evaluated on: **all held-out districts (validation + test)** · classification threshold 0.18 · High band at p >= 0.3

Synthetic landholding-size band from farm_area_ha (not a model feature; not a protected attribute).

| Band | Parcels | Positives | Prevalence | Mean p | ROC-AUC | Precision | Recall | FPR | FNR | Selection rate | High-band rate |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Overall** | 1890 | 429 | 0.227 | 0.179 | 0.753 | 0.417 | 0.678 | 0.279 | 0.322 | 0.369 | 0.171 |
| Marginal (<1 ha) | 378 | 97 | 0.257 | 0.177 | 0.755 | 0.489 | 0.722 | 0.260 | 0.278 | 0.378 | 0.185 |
| Small (1-2 ha) | 587 | 129 | 0.220 | 0.180 | 0.750 | 0.401 | 0.674 | 0.284 | 0.326 | 0.370 | 0.175 |
| Semi-medium (2-4 ha) | 548 | 127 | 0.232 | 0.173 | 0.751 | 0.420 | 0.622 | 0.259 | 0.378 | 0.343 | 0.151 |
| Medium (4-10 ha) | 322 | 62 | 0.193 | 0.184 | 0.754 | 0.331 | 0.661 | 0.319 | 0.339 | 0.385 | 0.165 |
| Large (>=10 ha) | 55 | 14 | 0.255 | 0.220 | 0.835 | 0.538 | 1.000 | 0.293 | 0.000 | 0.473 | 0.255 |

⚠ = fewer than 30 parcels; excluded from disparity comparisons. Rates with a denominator below 10 are also excluded (see group notes).

## Disparities

| Metric | Lowest group | Value | Highest group | Value | Difference | Ratio |
|---|---|---|---|---|---|---|
| selection_rate | Semi-medium (2-4 ha) | 0.343 | Large (>=10 ha) | 0.473 | 0.130 | 0.726 |
| false_positive_rate | Semi-medium (2-4 ha) | 0.259 | Medium (4-10 ha) | 0.319 | 0.060 | 0.811 |
| false_negative_rate | Large (>=10 ha) | 0.000 | Semi-medium (2-4 ha) | 0.378 | 0.378 | 0.000 |
| precision | Medium (4-10 ha) | 0.331 | Large (>=10 ha) | 0.538 | 0.208 | 0.614 |
| recall | Semi-medium (2-4 ha) | 0.622 | Large (>=10 ha) | 1.000 | 0.378 | 0.622 |
| roc_auc | Small (1-2 ha) | 0.750 | Large (>=10 ha) | 0.835 | 0.084 | 0.899 |
| prevalence | Medium (4-10 ha) | 0.193 | Marginal (<1 ha) | 0.257 | 0.064 | 0.750 |
| mean_predicted_probability | Semi-medium (2-4 ha) | 0.173 | Large (>=10 ha) | 0.220 | 0.047 | 0.787 |

## Flags

- Selection-rate ratio 0.73 < 0.80 between Semi-medium (2-4 ha) and Large (>=10 ha) (informational four-fifths heuristic; prevalence also differs by group)
- False Negative Rate differs by 0.38 between Large (>=10 ha) and Semi-medium (2-4 ha)

## Group notes

