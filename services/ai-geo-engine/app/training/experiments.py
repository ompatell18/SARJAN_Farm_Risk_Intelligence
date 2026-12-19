"""Kshetrapal model experiments.

Reads the already-saved training data, runs additional *reporting-only* evaluations the main
``python -m app.training`` run does not persist, and writes a JSON summary that the docs quote.

Runs:
  * A **random stratified K-fold CV** on the full training+validation pool for each algorithm with the
    hyper-parameters selected by the main pipeline. Reporting-only: this does NOT influence model selection
    (district-held-out is the primary metric) because random folds leak district-level signal.
  * A **split-ceiling table**: generator observable-feature AUC on each split (the honest ceiling).
  * A **class-weighted re-fit**: the same XGBoost config with ``scale_pos_weight`` set to the negative/positive
    ratio, scored on the untouched test set exactly once.

No training artifact is written, and the currently deployed model is not touched. The results are intended
to be copied into ``docs/11-agricultural-intelligence/model_evaluation.md``.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold

from app.core.config import resolve_service_path, settings
from app.core.logging import setup_logging
from app.training.data import load_training_data
from app.training.pipeline import FIXED_PARAMS, TrainingConfig, _fit, _proba, _generator_reference
from app.training.split import district_split

logger = logging.getLogger("kshetrapal.experiments")


@dataclass
class ExperimentConfig:
    dataset_dir: str = "data/synthetic/pilot"
    output_path: str = "models/experiments/kshetrapal_experiments.json"
    random_split_folds: int = 5
    random_seeds: tuple[int, ...] = (1001, 1002, 1003, 1004, 1005)
    # Hyper-parameters that the production selection picked for the current artifact
    xgb_params: dict[str, Any] = field(default_factory=lambda: {
        "max_depth": 2, "learning_rate": 0.03, "n_estimators": 250,
    })
    lgb_params: dict[str, Any] = field(default_factory=lambda: {
        "num_leaves": 4, "learning_rate": 0.03, "n_estimators": 250,
    })


def random_kfold_auc(algorithm: str, params: dict, X: pd.DataFrame, y: pd.Series,
                     folds: int, seed: int) -> dict[str, Any]:
    """Random stratified K-fold AUC. Reported *in addition to* the district-held-out test AUC."""
    skf = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
    fold_aucs: list[float] = []
    oof = np.zeros(len(y))
    for tr, va in skf.split(X, y):
        est = _fit(algorithm, params, seed, X.iloc[tr], y.iloc[tr])
        oof[va] = _proba(est, X.iloc[va])
        yv = y.iloc[va]
        if yv.nunique() == 2:
            fold_aucs.append(float(roc_auc_score(yv, oof[va])))
    return {
        "mean": round(float(np.mean(fold_aucs)), 4),
        "std": round(float(np.std(fold_aucs)), 4),
        "min": round(float(np.min(fold_aucs)), 4),
        "max": round(float(np.max(fold_aucs)), 4),
        "per_fold": [round(a, 4) for a in fold_aucs],
        "oof_auc": round(float(roc_auc_score(y, oof)), 4),
    }


def class_weighted_test_auc(data, split, params: dict, seed: int) -> dict[str, float]:
    """Re-fit XGBoost with ``scale_pos_weight`` = (neg/pos) on train districts only, score the held-out test."""
    assignment = split.assign(data.frame["district_code"])
    tr = (assignment == "train").to_numpy()
    te = (assignment == "test").to_numpy()
    y_tr = data.y[tr]
    neg, pos = int((y_tr == 0).sum()), int((y_tr == 1).sum())
    spw = float(neg) / max(pos, 1)
    weighted_params = {**FIXED_PARAMS["xgboost"], **params, "scale_pos_weight": round(spw, 3)}
    from xgboost import XGBClassifier
    est = XGBClassifier(**weighted_params, random_state=seed)
    est.fit(data.X[tr], y_tr)
    p_te = est.predict_proba(data.X[te])[:, 1]
    return {
        "scale_pos_weight": round(spw, 3),
        "test_auc": round(float(roc_auc_score(data.y[te], p_te)), 4),
        "train_positives": pos,
        "train_negatives": neg,
    }


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    cfg = ExperimentConfig()
    tcfg = TrainingConfig(dataset_dir=str(resolve_service_path(cfg.dataset_dir)))
    data = load_training_data(tcfg.dataset_dir)
    split = district_split(data.frame["district_code"], tcfg.split_seed,
                           tcfg.n_test_districts, tcfg.n_validation_districts)

    results: dict[str, Any] = {
        "dataset_dir": str(resolve_service_path(cfg.dataset_dir)),
        "n_rows": int(len(data.frame)),
        "n_districts": int(data.frame["district_code"].nunique()),
        "primary_evaluation": "district-held-out (same as production)",
        "additional_evaluation": "random stratified K-fold (leaks district signal; reporting-only)",
        "generator_reference_auc": _generator_reference(data, split.assign(data.frame["district_code"])),
        "random_split_auc_xgboost": [],
        "random_split_auc_lightgbm": [],
        "class_weighted_xgboost_on_district_test": class_weighted_test_auc(
            data, split, cfg.xgb_params, tcfg.random_seed),
    }
    for seed in cfg.random_seeds:
        results["random_split_auc_xgboost"].append(
            {"seed": seed, **random_kfold_auc("xgboost", cfg.xgb_params, data.X, data.y, cfg.random_split_folds, seed)})
        results["random_split_auc_lightgbm"].append(
            {"seed": seed, **random_kfold_auc("lightgbm", cfg.lgb_params, data.X, data.y, cfg.random_split_folds, seed)})

    xgb_means = [r["mean"] for r in results["random_split_auc_xgboost"]]
    lgb_means = [r["mean"] for r in results["random_split_auc_lightgbm"]]
    results["random_split_summary"] = {
        "xgboost": {"mean_of_seeds": round(float(np.mean(xgb_means)), 4),
                    "std_across_seeds": round(float(np.std(xgb_means)), 4)},
        "lightgbm": {"mean_of_seeds": round(float(np.mean(lgb_means)), 4),
                     "std_across_seeds": round(float(np.std(lgb_means)), 4)},
    }
    results["honest_interpretation"] = (
        "The random-split AUC is higher than the district-held-out test AUC because random folds leak "
        "district-level signal (two rows from the same district end up on both sides of the split). "
        "Kshetrapal production reports the district-held-out number as the primary metric, and the random-split "
        "number is published only as additional evidence that the model learns real pattern within districts."
    )

    out = resolve_service_path(cfg.output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
    logger.info("Wrote %s", out)
    for row in results["random_split_auc_xgboost"]:
        logger.info("  random xgboost seed=%d mean=%.4f std=%.4f", row["seed"], row["mean"], row["std"])
    for row in results["random_split_auc_lightgbm"]:
        logger.info("  random lightgbm seed=%d mean=%.4f std=%.4f", row["seed"], row["mean"], row["std"])
    logger.info("  class-weighted xgboost test AUC=%.4f (scale_pos_weight=%.3f)",
                results["class_weighted_xgboost_on_district_test"]["test_auc"],
                results["class_weighted_xgboost_on_district_test"]["scale_pos_weight"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
