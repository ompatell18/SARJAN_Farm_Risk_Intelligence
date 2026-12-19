"""Training pipeline: district split -> grouped-CV tuning -> validation selection -> test evaluation.

Data usage discipline
---------------------
* **Training districts**: hyper-parameter search (district-grouped K-fold CV), the
  classification threshold (from out-of-fold training predictions) and the final fit.
* **Validation districts**: model selection between XGBoost and LightGBM only.
* **Test districts**: evaluated once, after selection; never used for any decision.
"""

from __future__ import annotations

import itertools
import logging
import platform
import time
import warnings
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

from app.datasets.synthetic.dictionary import spec_for
from app.scoring.artifacts import ARTIFACT_SCHEMA_VERSION, TreeModel, save_artifact
from app.scoring.feature_contract import (
    CATEGORICAL_FEATURES,
    EXCLUDED_FEATURES,
    FORBIDDEN_COLUMNS,
    MODEL_FEATURES,
    NUMERIC_FEATURES,
    REGIONAL_FEATURES,
    TARGET,
    availability,
)
from app.training.data import TrainingData, load_training_data
from app.training.evaluation import best_f1_threshold, classification_metrics
from app.training.split import DistrictSplit, district_split

logger = logging.getLogger(__name__)

ALGORITHMS = ("xgboost", "lightgbm")
SYNTHETIC_DISCLAIMER = (
    "Trained exclusively on SYNTHETIC data with PROXY outcome labels (Phase 2 generator). NDVI inputs are simulated "
    "satellite proxies, not Sentinel-2 observations. Scores do not establish real-world borrower creditworthiness "
    "and are decision-support information only, not an automated lending decision."
)
TARGET_DEFINITION = ("target_high_risk = 1 when the synthetic loan became >= 90 days past due or was restructured "
                     "within 12 months of sanction; 0 otherwise.")
PREDICTION_POINT = ("Loan sanction review: after the five history seasons (Kharif 2021 - Kharif 2023) are observed "
                    "and the proposed loan terms are known, before the financed Rabi 2023-24 season begins.")

DEFAULT_GRIDS: dict[str, dict[str, list]] = {
    "xgboost": {"max_depth": [2, 3], "learning_rate": [0.02, 0.03, 0.05],
                "n_estimators": [300, 600], "min_child_weight": [5, 15]},
    "lightgbm": {"num_leaves": [4, 8], "learning_rate": [0.02, 0.03, 0.05],
                 "n_estimators": [300, 600], "min_child_samples": [30, 60]},
}
FAST_GRIDS: dict[str, dict[str, list]] = {
    "xgboost": {"max_depth": [3], "learning_rate": [0.06], "n_estimators": [120], "min_child_weight": [5]},
    "lightgbm": {"num_leaves": [8], "learning_rate": [0.06], "n_estimators": [120], "min_child_samples": [30]},
}
FIXED_PARAMS: dict[str, dict[str, Any]] = {
    "xgboost": {"subsample": 0.8, "colsample_bytree": 0.8, "reg_lambda": 2.0,
                "objective": "binary:logistic", "eval_metric": "logloss", "tree_method": "hist", "n_jobs": 4},
    "lightgbm": {"subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.8,
                 "reg_lambda": 2.0, "objective": "binary", "deterministic": True, "force_col_wise": True,
                 "n_jobs": 4, "verbose": -1},
}


@dataclass
class TrainingConfig:
    dataset_dir: str = "data/synthetic/pilot"
    output_dir: str = "models"
    split_seed: int = 2026
    n_test_districts: int = 4
    n_validation_districts: int = 4
    cv_folds: int = 4
    random_seed: int = 42
    version_prefix: str = "3.0.0"
    fast: bool = False  # tiny grids, for tests / smoke runs
    sensitivity_splits: int = 10
    max_univariate_auc: float = 0.80
    risk_band_medium_min: float = 0.15
    risk_band_high_min: float = 0.30
    grids: dict[str, dict[str, list]] = field(default_factory=dict)

    def effective_grids(self) -> dict[str, dict[str, list]]:
        return self.grids or (FAST_GRIDS if self.fast else DEFAULT_GRIDS)


class LeakageCheckError(RuntimeError):
    pass


def make_estimator(algorithm: str, params: dict, seed: int) -> Any:
    if algorithm == "xgboost":
        from xgboost import XGBClassifier

        return XGBClassifier(**FIXED_PARAMS["xgboost"], **params, random_state=seed)
    from lightgbm import LGBMClassifier

    return LGBMClassifier(**FIXED_PARAMS["lightgbm"], **params, random_state=seed)


def _fit(algorithm: str, params: dict, seed: int, X: pd.DataFrame, y: pd.Series) -> Any:
    est = make_estimator(algorithm, params, seed)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=UserWarning)
        est.fit(X, y)
    return est


def _proba(est: Any, X: pd.DataFrame) -> np.ndarray:
    return est.predict_proba(X)[:, 1]


# ── leakage & split integrity ─────────────────────────────────────────────────


def run_leakage_checks(data: TrainingData, split: DistrictSplit, assignment: pd.Series,
                       max_univariate_auc: float) -> list[dict]:
    checks: list[dict] = []

    def add(name: str, passed: bool, detail: str) -> None:
        checks.append({"name": name, "passed": bool(passed), "detail": detail})

    feats = set(MODEL_FEATURES)
    add("no_forbidden_columns_in_features", not feats & FORBIDDEN_COLUMNS,
        f"forbidden present: {sorted(feats & FORBIDDEN_COLUMNS)}")
    add("excluded_features_not_used", not feats & set(EXCLUDED_FEATURES),
        f"excluded: {sorted(EXCLUDED_FEATURES)}")
    bad_doc = [f for f in MODEL_FEATURES
               if (s := spec_for("model_features", f)) is None or not s.training.startswith("yes")]
    add("features_documented_as_trainable_in_phase2_dictionary", not bad_doc, f"violations: {bad_doc}")
    no_avail = []
    for f in MODEL_FEATURES:
        try:
            availability(f)
        except KeyError:
            no_avail.append(f)
    add("every_feature_available_at_prediction_point", not no_avail, f"undeclared: {no_avail}")

    # District-identifier proxies: features constant within every district, unless declared regional observations.
    constant = [f for f in NUMERIC_FEATURES
                if (data.frame.groupby("district_code")[f].nunique() <= 1).all()]
    proxies = [f for f in constant if f not in REGIONAL_FEATURES]
    add("no_undeclared_district_constant_features", not proxies,
        f"undeclared district-constant features: {proxies}; declared regional observations: "
        f"{sorted(set(constant) & REGIONAL_FEATURES)}")

    sets = {k: set(getattr(split, k)) for k in ("train", "validation", "test")}
    disjoint = not (sets["train"] & sets["validation"] or sets["train"] & sets["test"]
                    or sets["validation"] & sets["test"])
    complete = set().union(*sets.values()) == set(data.frame["district_code"])
    add("district_sets_disjoint_and_complete", disjoint and complete,
        f"train {len(sets['train'])}, validation {len(sets['validation'])}, test {len(sets['test'])} districts")
    per_district = data.frame.assign(split=assignment.to_numpy()).groupby("district_code")["split"].nunique()
    add("each_district_in_exactly_one_split", (per_district == 1).all(), "no district spans two splits")
    pid_splits = data.frame.assign(split=assignment.to_numpy()).groupby("parcel_id")["split"].nunique()
    add("parcels_disjoint_across_splits", (pid_splits == 1).all() and data.frame["parcel_id"].is_unique,
        f"{len(pid_splits)} parcels each in one split")

    tr = (assignment == "train").to_numpy()
    y_tr = data.y.to_numpy()[tr]
    aucs = {}
    for f in MODEL_FEATURES:
        x = data.X[f].to_numpy()[tr]
        if np.unique(x).size > 1:
            a = roc_auc_score(y_tr, x)
            aucs[f] = max(a, 1 - a)
    worst = max(aucs, key=aucs.get)
    add("no_single_feature_near_perfect_on_training", aucs[worst] <= max_univariate_auc,
        f"max univariate training AUC {aucs[worst]:.3f} ({worst}); limit {max_univariate_auc}")
    return checks


# ── tuning ────────────────────────────────────────────────────────────────────


def grouped_cv_search(algorithm: str, grid: dict[str, list], X: pd.DataFrame, y: pd.Series,
                      groups: pd.Series, folds: int, seed: int) -> dict:
    n_groups = groups.nunique()
    folds = min(folds, n_groups)
    gkf = GroupKFold(n_splits=folds)
    fold_idx = list(gkf.split(X, y, groups))
    keys = list(grid)
    results = []
    best = None
    for combo in itertools.product(*(grid[k] for k in keys)):
        params = dict(zip(keys, combo, strict=True))
        oof = np.zeros(len(y))
        fold_aucs = []
        for tr_i, va_i in fold_idx:
            est = _fit(algorithm, params, seed, X.iloc[tr_i], y.iloc[tr_i])
            oof[va_i] = _proba(est, X.iloc[va_i])
            yv = y.iloc[va_i]
            fold_aucs.append(roc_auc_score(yv, oof[va_i]) if yv.nunique() == 2 else np.nan)
        rec = {"params": params, "mean_fold_auc": round(float(np.nanmean(fold_aucs)), 4),
               "std_fold_auc": round(float(np.nanstd(fold_aucs)), 4),
               "oof_auc": round(float(roc_auc_score(y, oof)), 4)}
        results.append(rec)
        if best is None or rec["mean_fold_auc"] > best[0]["mean_fold_auc"]:
            best = (rec, oof)
    assert best is not None
    return {"best_params": best[0]["params"], "best": best[0], "oof_predictions": best[1],
            "folds": folds, "fold_districts": [sorted(groups.iloc[va].unique().tolist()) for _, va in fold_idx],
            "results": sorted(results, key=lambda r: -r["mean_fold_auc"])}


# ── main entry point ──────────────────────────────────────────────────────────


@dataclass
class TrainingResult:
    model_version: str
    algorithm: str
    artifact_dir: Path
    metadata: dict
    test_frame: pd.DataFrame  # held-out test rows with predictions (for fairness / examples)


def _split_summary(frame: pd.DataFrame, assignment: pd.Series, split: DistrictSplit) -> dict:
    out = {}
    for name in ("train", "validation", "test"):
        m = (assignment == name).to_numpy()
        sub = frame[m]
        out[name] = {
            "districts": list(getattr(split, name)),
            "district_count": len(getattr(split, name)),
            "parcels": int(m.sum()),
            "positives": int(sub[TARGET].sum()),
            "prevalence": round(float(sub[TARGET].mean()), 4),
            "per_district": {d: {"parcels": int(len(g)), "prevalence": round(float(g[TARGET].mean()), 4)}
                             for d, g in sub.groupby("district_code")},
        }
    return out


def _sensitivity(data: TrainingData, cfg: TrainingConfig, best_params: dict[str, dict]) -> dict:
    """Re-run train/test with alternative district splits (fixed hyper-parameters) to show split variance.

    Reporting only: never used for tuning, selection or threshold choice.
    """
    out: dict[str, Any] = {"seeds": [], "auc": {a: [] for a in ALGORITHMS}}
    if cfg.sensitivity_splits <= 0:
        return out
    seeds = [cfg.split_seed + 1000 + i for i in range(cfg.sensitivity_splits)]
    for s in seeds:
        sp = district_split(data.frame["district_code"], s, cfg.n_test_districts, cfg.n_validation_districts)
        asg = sp.assign(data.frame["district_code"])
        tr = (asg != "test").to_numpy()  # train + validation districts
        te = (asg == "test").to_numpy()
        if data.y[te].nunique() < 2:
            continue
        out["seeds"].append(s)
        for a in ALGORITHMS:
            est = _fit(a, best_params[a], cfg.random_seed, data.X[tr], data.y[tr])
            out["auc"][a].append(round(float(roc_auc_score(data.y[te], _proba(est, data.X[te]))), 4))
    out["summary"] = {a: {"mean": round(float(np.mean(v)), 4), "std": round(float(np.std(v)), 4),
                          "min": float(np.min(v)), "max": float(np.max(v))}
                      for a, v in out["auc"].items() if v}
    return out


def _generator_reference(data: TrainingData, assignment: pd.Series) -> dict:
    """Diagnostic only (possible because the data is synthetic): AUC of the Phase 2 generator's own
    observable risk score and true probability on each split. Indicates the achievable ceiling for
    any model on the exported features. Never used for training, selection or thresholds.
    """
    try:
        from app.datasets.synthetic import SyntheticDatasetConfig, generate_dataset
        from app.datasets.synthetic.validation import table_hash

        cfg = dict(data.manifest["config"])
        cfg["formats"] = tuple(cfg.get("formats", ("parquet",)))
        ds = generate_dataset(SyntheticDatasetConfig(**cfg))
        if table_hash(ds.processed["model_features"]) != data.manifest.get("content_hashes", {}).get("model_features"):
            return {"available": False, "reason": "regenerated dataset does not match the manifest content hash"}
    except Exception as exc:  # pragma: no cover - diagnostic must never break training
        return {"available": False, "reason": f"could not regenerate dataset: {exc}"}
    ref = pd.DataFrame({"parcel_id": ds.raw["parcels"]["parcel_id"], "obs": ds.diagnostics["observable_logit"],
                        "prob": ds.diagnostics["probability"]})
    f = data.frame[["parcel_id", TARGET]].assign(split=assignment.to_numpy()).merge(ref, on="parcel_id")
    out: dict[str, Any] = {"available": True, "note": (
        "AUC of the generator's observable-feature risk score (practical ceiling for models on the exported "
        "features) and of the true generating probability (also includes unobservable latent factors and the "
        "outcome-season shock). Diagnostic only.")}
    for k in ("train", "validation", "test"):
        g = f[f["split"] == k]
        out[k] = {"observable_score_auc": round(float(roc_auc_score(g[TARGET], g["obs"])), 4),
                  "true_probability_auc": round(float(roc_auc_score(g[TARGET], g["prob"])), 4)}
    return out


def train(cfg: TrainingConfig) -> TrainingResult:
    import lightgbm
    import shap
    import sklearn
    import xgboost

    t0 = time.perf_counter()
    data = load_training_data(cfg.dataset_dir)
    split = district_split(data.frame["district_code"], cfg.split_seed, cfg.n_test_districts,
                           cfg.n_validation_districts)
    assignment = split.assign(data.frame["district_code"])
    checks = run_leakage_checks(data, split, assignment, cfg.max_univariate_auc)
    failed = [c for c in checks if not c["passed"]]
    if failed:
        raise LeakageCheckError("; ".join(f"{c['name']}: {c['detail']}" for c in failed))

    masks = {k: (assignment == k).to_numpy() for k in ("train", "validation", "test")}
    X, y = data.X, data.y
    Xtr, ytr = X[masks["train"]], y[masks["train"]]
    groups_tr = data.frame.loc[masks["train"], "district_code"]

    per_algo: dict[str, dict] = {}
    estimators: dict[str, Any] = {}
    for algo in ALGORITHMS:
        logger.info("Tuning %s with district-grouped CV on %d training districts", algo, groups_tr.nunique())
        search = grouped_cv_search(algo, cfg.effective_grids()[algo], Xtr, ytr, groups_tr, cfg.cv_folds,
                                   cfg.random_seed)
        threshold = best_f1_threshold(ytr.to_numpy(), search["oof_predictions"])
        est = _fit(algo, search["best_params"], cfg.random_seed, Xtr, ytr)
        estimators[algo] = est
        metrics = {
            "cv_out_of_fold_train": classification_metrics(ytr.to_numpy(), search["oof_predictions"], threshold),
            "train_in_sample": classification_metrics(ytr.to_numpy(), _proba(est, Xtr), threshold),
            "validation": classification_metrics(y[masks["validation"]].to_numpy(),
                                                 _proba(est, X[masks["validation"]]), threshold),
        }
        per_algo[algo] = {"best_params": search["best_params"], "fixed_params": FIXED_PARAMS[algo],
                          "threshold": threshold, "cv": {k: v for k, v in search.items() if k != "oof_predictions"},
                          "metrics": metrics}

    # Model selection on validation districts only.
    def key(a: str) -> tuple[float, float]:
        v = per_algo[a]["metrics"]["validation"]
        return (v["roc_auc"], v["pr_auc"])

    selected = max(ALGORITHMS, key=key)
    other = [a for a in ALGORITHMS if a != selected][0]
    selection = {
        "rule": "Highest validation-district ROC-AUC (tie-break: PR-AUC). Test districts are not consulted.",
        "selected": selected,
        "validation_roc_auc": {a: per_algo[a]["metrics"]["validation"]["roc_auc"] for a in ALGORITHMS},
        "validation_pr_auc": {a: per_algo[a]["metrics"]["validation"]["pr_auc"] for a in ALGORITHMS},
    }

    # Single final evaluation on test districts (both models reported for the comparison).
    test_preds = {}
    for algo in ALGORITHMS:
        p = _proba(estimators[algo], X[masks["test"]])
        test_preds[algo] = p
        per_algo[algo]["metrics"]["test"] = classification_metrics(y[masks["test"]].to_numpy(), p,
                                                                   per_algo[algo]["threshold"])

    test_frame = data.frame[masks["test"]].copy()
    test_frame["predicted_probability"] = test_preds[selected]
    heldout_frame = data.frame[masks["test"] | masks["validation"]].copy()
    heldout_frame["predicted_probability"] = _proba(estimators[selected], heldout_frame[MODEL_FEATURES])
    per_district_test = {}
    for d, g in test_frame.groupby("district_code"):
        per_district_test[d] = {
            "parcels": int(len(g)), "prevalence": round(float(g[TARGET].mean()), 4),
            "roc_auc": round(float(roc_auc_score(g[TARGET], g["predicted_probability"])), 4)
            if g[TARGET].nunique() == 2 else None,
            "mean_predicted": round(float(g["predicted_probability"].mean()), 4),
        }

    sensitivity = _sensitivity(data, cfg, {a: per_algo[a]["best_params"] for a in ALGORITHMS})
    generator_reference = _generator_reference(data, assignment)

    # SHAP global importance + base value for the selected model.
    model = TreeModel.from_estimator(selected, estimators[selected])
    from app.explainability.shap_explainer import ShapExplainer

    explainer = ShapExplainer(model)
    contrib = explainer.contributions(X[masks["test"]])
    global_importance = dict(sorted(
        ((f, round(float(v), 5)) for f, v in zip(MODEL_FEATURES, np.abs(contrib.values).mean(axis=0), strict=True)),
        key=lambda kv: -kv[1]))

    tr_frame = data.frame[masks["train"]]
    reference = {f: {"median": float(tr_frame[f].median()), "p10": float(tr_frame[f].quantile(0.10)),
                     "p90": float(tr_frame[f].quantile(0.90)), "min": float(tr_frame[f].min()),
                     "max": float(tr_frame[f].max())} for f in NUMERIC_FEATURES}

    st_row = X[masks["test"]].iloc[0]
    dataset_ref = data.reference()
    version = f"{cfg.version_prefix}-{selected}-{dataset_ref['model_features_parquet_sha256'][:8]}"
    trained_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    metadata = {
        "artifact_schema_version": ARTIFACT_SCHEMA_VERSION,
        "model_name": "Kshetrapal Synthetic Farm Credit Risk Model",
        "model_version": version,
        "algorithm": selected,
        "model_type": "XGBoost gradient-boosted trees (binary:logistic)" if selected == "xgboost"
        else "LightGBM gradient-boosted trees (binary)",
        "trained_at_utc": trained_at,
        "training_duration_seconds": None,
        "synthetic_data_warning": SYNTHETIC_DISCLAIMER,
        "target_definition": TARGET_DEFINITION,
        "prediction_point": PREDICTION_POINT,
        "feature_names": MODEL_FEATURES,
        "feature_count": len(MODEL_FEATURES),
        "numeric_features": list(NUMERIC_FEATURES),
        "categorical_features": {k: list(v) for k, v in CATEGORICAL_FEATURES.items()},
        "feature_availability": {f: availability(f) for f in MODEL_FEATURES},
        "excluded_features": EXCLUDED_FEATURES,
        "regional_features": sorted(REGIONAL_FEATURES),
        "forbidden_columns": sorted(FORBIDDEN_COLUMNS),
        "hyperparameters": {**FIXED_PARAMS[selected], **per_algo[selected]["best_params"],
                            "random_state": cfg.random_seed},
        "classification_threshold": per_algo[selected]["threshold"],
        "risk_bands": {"medium_min": cfg.risk_band_medium_min, "high_min": cfg.risk_band_high_min},
        "classification_threshold_method": "F1-maximising threshold on out-of-fold predictions of the "
                                           "training districts (district-grouped CV)",
        "training_config": {**asdict(cfg), "grids": cfg.effective_grids()},
        "dataset": dataset_ref,
        "split": {"method": "Seeded permutation of sorted district codes; first n_test -> test, next "
                            "n_validation -> validation, rest -> train. No district appears in two splits.",
                  **split.to_dict(), "summary": _split_summary(data.frame, assignment, split)},
        "leakage_checks": checks,
        "model_selection": selection,
        "metrics": {
            "selected": {k: per_algo[selected]["metrics"][k] for k in ("cv_out_of_fold_train", "validation", "test")},
            "comparison": per_algo,
            "test_per_district_selected": per_district_test,
            "split_sensitivity_analysis": sensitivity,
            "generator_reference_auc": generator_reference,
        },
        "shap": {"method": "shap.TreeExplainer (exact TreeSHAP, raw log-odds output)",
                 "expected_value_log_odds": explainer.expected_value,
                 "global_mean_abs_shap_test": global_importance},
        "reason_reference": reference,
        "library_versions": {"python": platform.python_version(), "xgboost": xgboost.__version__,
                             "lightgbm": lightgbm.__version__, "shap": shap.__version__,
                             "scikit-learn": sklearn.__version__, "numpy": np.__version__,
                             "pandas": pd.__version__},
        "self_test": {"features": [float(v) for v in st_row.to_numpy()],
                      "probability": float(model.predict_proba(st_row.to_frame().T)[0])},
    }
    metadata["training_duration_seconds"] = round(time.perf_counter() - t0, 2)

    from app.training.fairness import fairness_assessment, fairness_markdown
    from app.training.reports import evaluation_markdown

    fairness = fairness_assessment(test_frame, metadata)
    fairness["secondary_heldout"] = fairness_assessment(
        heldout_frame, metadata, evaluated_on="all held-out districts (validation + test)")
    metadata["fairness_summary"] = {"test": fairness["summary"],
                                    "heldout_validation_plus_test": fairness["secondary_heldout"]["summary"]}
    extra = {
        "feature_columns.json": {"features": MODEL_FEATURES, "target": TARGET},
        "training_config.json": metadata["training_config"],
        "metrics.json": metadata["metrics"],
        "evaluation/evaluation_report.md": evaluation_markdown(metadata),
        "evaluation/fairness_report.json": fairness,
        "evaluation/fairness_report.md": fairness_markdown(fairness, metadata),
        "evaluation/test_predictions.csv": test_frame[["parcel_id", "district_code", "farm_area_ha", TARGET,
                                                       "predicted_probability"]].to_csv(index=False,
                                                                                         lineterminator="\n"),
    }
    artifact_dir = save_artifact(Path(cfg.output_dir), model, metadata, extra)
    logger.info("Selected %s (%s) -> %s", selected, version, artifact_dir)
    return TrainingResult(version, selected, artifact_dir, metadata, test_frame)


def run_training(cfg: TrainingConfig | None = None) -> TrainingResult:
    return train(cfg or TrainingConfig())
