# Fairness Assessment – Landholding-Size Bands (`3.0.0-xgboost-313e2c47`)

> Trained exclusively on SYNTHETIC data with PROXY outcome labels (Phase 2 generator). NDVI inputs are simulated satellite proxies, not Sentinel-2 observations. Scores do not establish real-world borrower creditworthiness and are decision-support information only, not an automated lending decision.

Evaluated on: **test districts** · classification threshold 0.22 · High band at p >= 0.3

Synthetic landholding-size band from farm_area_ha (not a model feature; not a protected attribute).

| Band | Parcels | Positives | Prevalence | Mean p | ROC-AUC | Precision | Recall | FPR | FNR | Selection rate | High-band rate |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Overall** | 881 | 170 | 0.193 | 0.181 | 0.751 | 0.402 | 0.594 | 0.211 | 0.406 | 0.285 | 0.196 |
| Marginal (<1 ha) | 173 | 29 | 0.168 | 0.162 | 0.756 | 0.378 | 0.586 | 0.194 | 0.414 | 0.260 | 0.168 |
| Small (1-2 ha) | 269 | 45 | 0.167 | 0.175 | 0.734 | 0.320 | 0.533 | 0.228 | 0.467 | 0.279 | 0.167 |
| Semi-medium (2-4 ha) | 248 | 51 | 0.206 | 0.186 | 0.694 | 0.414 | 0.569 | 0.208 | 0.431 | 0.282 | 0.198 |
| Medium (4-10 ha) | 158 | 36 | 0.228 | 0.192 | 0.821 | 0.500 | 0.667 | 0.197 | 0.333 | 0.304 | 0.247 |
| Large (>=10 ha) | 33 | 9 | 0.273 | 0.246 | n/a | 0.538 | 0.778 | 0.250 | 0.222 | 0.394 | 0.333 |

⚠ = fewer than 30 parcels; excluded from disparity comparisons. Rates with a denominator below 10 are also excluded (see group notes).

## Disparities

| Metric | Lowest group | Value | Highest group | Value | Difference | Ratio |
|---|---|---|---|---|---|---|
| selection_rate | Marginal (<1 ha) | 0.260 | Large (>=10 ha) | 0.394 | 0.134 | 0.660 |
| false_positive_rate | Marginal (<1 ha) | 0.194 | Large (>=10 ha) | 0.250 | 0.056 | 0.778 |
| false_negative_rate | Medium (4-10 ha) | 0.333 | Small (1-2 ha) | 0.467 | 0.133 | 0.714 |
| precision | Small (1-2 ha) | 0.320 | Large (>=10 ha) | 0.538 | 0.218 | 0.594 |
| recall | Small (1-2 ha) | 0.533 | Medium (4-10 ha) | 0.667 | 0.133 | 0.800 |
| roc_auc | Semi-medium (2-4 ha) | 0.694 | Medium (4-10 ha) | 0.821 | 0.127 | 0.845 |
| prevalence | Small (1-2 ha) | 0.167 | Large (>=10 ha) | 0.273 | 0.105 | 0.614 |
| mean_predicted_probability | Marginal (<1 ha) | 0.162 | Large (>=10 ha) | 0.246 | 0.084 | 0.659 |

## Flags

- Selection-rate ratio 0.66 < 0.80 between Marginal (<1 ha) and Large (>=10 ha) (informational four-fifths heuristic; prevalence also differs by group)
- False Negative Rate differs by 0.13 between Medium (4-10 ha) and Small (1-2 ha)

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



Evaluated on: **all held-out districts (validation + test)** · classification threshold 0.22 · High band at p >= 0.3

Synthetic landholding-size band from farm_area_ha (not a model feature; not a protected attribute).

| Band | Parcels | Positives | Prevalence | Mean p | ROC-AUC | Precision | Recall | FPR | FNR | Selection rate | High-band rate |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Overall** | 1890 | 454 | 0.240 | 0.203 | 0.799 | 0.494 | 0.705 | 0.228 | 0.295 | 0.343 | 0.245 |
| Marginal (<1 ha) | 378 | 103 | 0.273 | 0.206 | 0.796 | 0.544 | 0.718 | 0.226 | 0.282 | 0.360 | 0.254 |
| Small (1-2 ha) | 587 | 139 | 0.237 | 0.207 | 0.797 | 0.469 | 0.712 | 0.250 | 0.288 | 0.359 | 0.240 |
| Semi-medium (2-4 ha) | 548 | 131 | 0.239 | 0.195 | 0.802 | 0.535 | 0.695 | 0.189 | 0.305 | 0.310 | 0.223 |
| Medium (4-10 ha) | 322 | 67 | 0.208 | 0.198 | 0.796 | 0.404 | 0.657 | 0.255 | 0.343 | 0.339 | 0.273 |
| Large (>=10 ha) | 55 | 14 | 0.255 | 0.231 | 0.866 | 0.545 | 0.857 | 0.244 | 0.143 | 0.400 | 0.309 |

⚠ = fewer than 30 parcels; excluded from disparity comparisons. Rates with a denominator below 10 are also excluded (see group notes).

## Disparities

| Metric | Lowest group | Value | Highest group | Value | Difference | Ratio |
|---|---|---|---|---|---|---|
| selection_rate | Semi-medium (2-4 ha) | 0.310 | Large (>=10 ha) | 0.400 | 0.090 | 0.775 |
| false_positive_rate | Semi-medium (2-4 ha) | 0.189 | Medium (4-10 ha) | 0.255 | 0.066 | 0.743 |
| false_negative_rate | Large (>=10 ha) | 0.143 | Medium (4-10 ha) | 0.343 | 0.200 | 0.416 |
| precision | Medium (4-10 ha) | 0.404 | Large (>=10 ha) | 0.545 | 0.142 | 0.740 |
| recall | Medium (4-10 ha) | 0.657 | Large (>=10 ha) | 0.857 | 0.200 | 0.766 |
| roc_auc | Medium (4-10 ha) | 0.796 | Large (>=10 ha) | 0.866 | 0.070 | 0.919 |
| prevalence | Medium (4-10 ha) | 0.208 | Marginal (<1 ha) | 0.273 | 0.064 | 0.764 |
| mean_predicted_probability | Semi-medium (2-4 ha) | 0.195 | Large (>=10 ha) | 0.231 | 0.036 | 0.842 |

## Flags

- Selection-rate ratio 0.78 < 0.80 between Semi-medium (2-4 ha) and Large (>=10 ha) (informational four-fifths heuristic; prevalence also differs by group)
- False Negative Rate differs by 0.20 between Large (>=10 ha) and Medium (4-10 ha)

## Group notes

