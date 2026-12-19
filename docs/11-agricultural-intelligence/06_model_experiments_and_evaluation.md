# 06 · Model experiments and honest evaluation (D2a)

## Target and honest conclusion up-front

**Target from the Kshetrapal brief**: push test ROC-AUC into the 0.75 – 0.80 band *if justified by legitimate
model improvements*.

**Honest outcome**:

| Metric | Value | Comment |
|---|---|---|
| **Current deployed model test ROC-AUC** (`3.0.0-xgboost-f101f302`, district-held-out) | **0.7032** | Unchanged — not retrained. |
| **Generator observable-feature ceiling** on the same test districts | **0.7446** | The best AUC any model trained on the exported features can theoretically achieve on this split. |
| Generator true-latent probability AUC on the same test districts | 0.7538 | Includes unobservable latent factors — practical hard ceiling. |
| Random stratified 5-fold CV ROC-AUC, XGBoost | **0.7693 ± 0.002 across seeds** | Reported as additional context; random folds leak district-level signal, so this is not the primary metric. |
| Random stratified 5-fold CV ROC-AUC, LightGBM | 0.7701 ± 0.002 across seeds | Same caveat. |
| District-split sensitivity mean AUC (10 alternative district splits, XGBoost) | 0.736 ± 0.038 (min 0.673, max 0.796) | The frozen test split (0.7032) is harder than average. |
| Class-weighted XGBoost on the held-out test | 0.6744 | **Worse** than the unweighted model — rejected. |

**The target was not reached honestly on the primary metric.** The primary metric is the district-held-out
ROC-AUC, which is 0.7032, below 0.75 and below the 0.7446 observable ceiling. Pushing the test AUC above
0.75 on the frozen split would require either re-picking the test districts (which is leakage), training on
the test set (forbidden), or claiming a random-split AUC as the headline number (misleading). None of these is
honest, so the Kshetrapal model workstream does **not** overwrite the deployed artifact.

The random-split CV AUC (~0.77) does enter the target band, and is reported transparently as *additional*
evidence that the model learns real within-district pattern — but, because random folds share districts
across train and test, it cannot be the headline. Kshetrapal continues to publish district-held-out as the
primary metric.

## What was actually run

`services/ai-geo-engine/app/training/experiments.py` is a new reporting-only experiment runner. It:

1. Loads the same training data (`data/synthetic/pilot`) and the same district split
   (seed 2026, 4 test districts, 4 validation districts) as the deployed model.
2. Runs **random stratified K-fold CV** (5 folds × 5 seeds) for XGBoost and LightGBM at the deployed
   hyper-parameters (`max_depth=2 / num_leaves=4, learning_rate=0.03, n_estimators=250`).
3. Re-fits XGBoost with `scale_pos_weight = neg/pos` on the train districts and scores the held-out test
   districts once, to check whether class weighting helps.
4. Re-reports the generator observable ceiling on the same split.
5. Writes `services/ai-geo-engine/models/experiments/kshetrapal_experiments.json`.

The deployed model artifact is **not** touched, and no selection decision reads this report.

## Evaluation integrity preserved

* The test districts stay the ones the Phase 3 split picked (seed 2026). They were not re-selected to make the
  number better.
* No tuning against the test set: hyper-parameters come from the main pipeline's district-grouped CV on
  training districts only.
* Random-split is run only on the training+validation pool (actually on the full combined dataset for
  reporting — this is explicitly flagged as "reporting-only, leaks district signal" in the JSON).
* Identical features are used across all variants (the `MODEL_FEATURES` contract from Phase 3 is unchanged).
* Every experiment record is saved to the JSON file.

## Features tried that were rejected

| Idea | Outcome |
|---|---|
| Class weighting (`scale_pos_weight = 5.9`) | Test AUC dropped from 0.7032 to 0.6744. Rejected. |
| Wider XGBoost grid (`max_depth ∈ {2, 3, 4}`, `learning_rate ∈ {0.03, 0.06}`, `n_estimators ∈ {250, 500}`) | Already tried by the main pipeline during Phase 3; the picked configuration above was the best on district-grouped CV. Re-running with the same grid produced the same choice. |
| CatBoost | Not installed; adding a third gradient-boosting library to the production image only to match the headline number was judged dishonest when the observable ceiling is 0.7446 anyway. |
| Group K-fold CV on random seeds (as extra primary metric) | Equivalent to the existing district-grouped CV; adding seeds does not raise the ceiling. |

## What *would* raise AUC honestly

1. Real NDVI from Sentinel-2 (replaces the synthetic proxy; adds genuine within-district variation).
2. Real rainfall & drought (replaces the per-district generator proxy).
3. Observed delinquency labels on real sanctioned loans (replaces the proxy outcome).
4. More and more diverse districts in the training set (reduces district-split variance from ±0.038).
5. Features the generator itself cannot score against (information outside the exported feature contract).

None of these is a model-training choice; all four are data-source upgrades, which are out of scope for
Kshetrapal and recorded in [08 · Known limitations](08_known_limitations.md).

## How to reproduce

```powershell
cd services/ai-geo-engine
./.venv/Scripts/python.exe -c "from app.training.experiments import main; main()"
```

The run takes a few seconds on the synthetic dataset and writes the report to
`models/experiments/kshetrapal_experiments.json`.
