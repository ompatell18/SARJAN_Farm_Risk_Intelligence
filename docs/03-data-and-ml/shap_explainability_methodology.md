# SHAP Explainability Methodology – Kshetrapal Phase 3

> Explanations describe **how this model arrived at its score**. They show associations the model learned from **synthetic** data. They are not causal statements about a farm or a borrower. Every response states that it is decision support, not an automated lending decision.

Code: `app/explainability/shap_explainer.py`, `app/explainability/reason_codes.py`, `app/scoring/service.py`.

## 1. Contributions

- `shap.TreeExplainer` (SHAP 0.54.1) runs on the native booster and computes exact TreeSHAP values in **log-odds** units.
- **Base value.** SHAP's own `expected_value` is estimated from subsampled node covers. It differed from XGBoost's native bias by about 2e-3 log-odds. The service therefore uses the **booster's own TreeSHAP bias term** (the `pred_contribs` bias column) as the base value. The per-feature values are identical to the native contributions; the tests check this.
- **Additivity check on every request:** `|base + Σ contributions − model log-odds| ≤ 1e-3`. If it fails, an `ExplanationError` is raised and **no prediction is returned**:
  - single predict returns HTTP 500 with a controlled error;
  - in a batch, the failing record gets status `error` and the other records still succeed.
- **Categorical features.** The one-hot columns of a categorical feature are summed into one contribution per feature (`feature_contributions`). Their total is unchanged.
- **Signs.** A positive contribution means the feature pushed the estimated risk **up** relative to the model's average. A negative contribution means it pushed risk down (protective).

## 2. Response content

| Field | Meaning |
|---|---|
| `predicted_probability` | Model probability of the synthetic high-risk proxy outcome |
| `risk_score` | `round(100 × probability)`, from 0 to 100 |
| `risk_band` | Low / Medium / High from configurable thresholds (default: Low < 0.15 ≤ Medium < 0.30 ≤ High). Set with `RISK_BAND_MEDIUM_MIN` / `RISK_BAND_HIGH_MIN`. **These are not an approved lending policy** |
| `top_risk_contributors` | Up to `EXPLANATION_TOP_N` (default 5) features with the largest positive contributions |
| `protective_contributors` | Up to 5 features with the most negative contributions |
| `reason_codes` | Human-readable reasons. Each must be supported by both the feature value and the contribution (see §3) |
| `feature_contributions` | Contribution of every feature (categoricals grouped), in log-odds |
| `base_value_log_odds` | Model average in log-odds. `base + Σ feature_contributions ≈ logit(probability)` |

## 3. Controlled reason-code mapping

Every feature has exactly one entry in a fixed table (`reason_codes.py`). Codes are grouped by family: DRT drought, RAI rainfall, TMP temperature, IRR irrigation, MKT market/road, VEG synthetic vegetation index, CRP crop vigour and history, LON loan terms, SOI soil. Each numeric entry declares which side is risky (`HIGH` or `LOW`), a risk text and a protective text. Some entries also have a "best" text, for example "No fallow seasons in the history".

A reason is emitted **only when all of these hold**:

1. `|contribution| ≥ EXPLANATION_MIN_ABS_CONTRIBUTION` (default 0.01 log-odds).
2. **Numeric features.** The value must sit on the matching side of the **training-district median**:
   - risk text: contribution > 0 and value strictly on the risky side;
   - protective text: contribution < 0 and value strictly on the protective side;
   - best text: contribution < 0 and value exactly at the most favourable value seen in training.
   
   If the sign and the value disagree, no reason is given. This can happen because tree interactions can make a below-median value push risk up.
3. **Categorical features.** The contribution sign must agree with the category's declared direction:
   - `irrigation_type = NONE` can only be a risk reason; canal, tubewell and drip can only be protective;
   - `road_type = KUCHCHA` can only be risk; `PAVED_ALL_WEATHER` can only be protective;
   - soil and crop types may go either way.
4. The texts are comparative ("than typical", meaning the median training parcel) and descriptive. They never contain causal words such as "because", "causes" or "will default". NDVI reasons are labelled as synthetic.

Each reason code carries the code, feature, direction, text, input value, training median and contribution, so a reviewer can trace it.

**At least one valid explanation is guaranteed.** If no reason survives these rules, the service raises `ExplanationError` rather than returning a prediction without an explanation. On the full 5,000-parcel pilot, every parcel received between 4 and 10 reason codes (mean 8.7).

## 4. Real examples (model `3.0.0-xgboost-f101f302`, test-district parcels)

**SYN-GJ-MSN-000180** – p = 0.715, score 71, **High**
- Increases risk:
  - CRP01 "Lower crop vigour than typical" (+0.710)
  - IRR04 "Lower seasonal water availability than typical" (+0.239)
  - CRP02 "Weaker worst-season crop vigour than typical" (+0.237)
  - MKT04 "Poor market accessibility (below typical)" (+0.228)
  - LON01 "Proposed loan higher relative to scale of finance than typical" (+0.224)

**SYN-GJ-MSN-000129** – p = 0.117, score 12, **Low**
- Increases risk:
  - LON01 (+0.162)
  - TMP02 "More variable seasonal temperatures than typical" (+0.091)
- Reduces risk:
  - MKT01 "Closer to an agricultural market than typical" (−0.194)
  - MKT04 "Better market accessibility than typical" (−0.157)

**SYN-GJ-MSN-000053** – p = 0.024, score 2, **Low**
- Reduces risk:
  - LON01 "Proposed loan lower relative to scale of finance than typical" (−0.536)
  - strong crop vigour (−0.503)
- Increases risk:
  - TMP02 (+0.220)
  - RAI01 "High rainfall variability (above typical)" (+0.027)

## 5. Global importance (mean |SHAP|, test districts)

`vigour_mean_5s` 0.355 · `loan_to_sof_ratio` 0.237 · `tmax_anomaly_std_c` 0.201 · `market_access_index` 0.169 · `vigour_min_5s` 0.139 · `irrigation_reliability` 0.136 · `distance_to_market_km` 0.136 · `drought_index_mean` 0.104.

## 6. Limitations

- SHAP explains the model, not the world. With correlated features (for example vigour and NDVI, or market distance and the access index), credit can be split between them somewhat arbitrarily.
- The reference point is the training-district median. "Typical" refers to the synthetic training population.
- `tmax_anomaly_std_c` varies mostly between districts, so it partly reflects regional effects.
