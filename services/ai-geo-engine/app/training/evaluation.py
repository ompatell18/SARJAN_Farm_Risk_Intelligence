"""Classification and calibration metrics."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_score,
    recall_score,
    roc_auc_score,
)


def best_f1_threshold(y: np.ndarray, p: np.ndarray) -> float:
    """Probability threshold maximising F1 (searched on a 0.01 grid)."""
    grid = np.round(np.arange(0.05, 0.81, 0.01), 2)
    scores = [f1_score(y, (p >= t).astype(int), zero_division=0) for t in grid]
    return float(grid[int(np.argmax(scores))])


def calibration_table(y: np.ndarray, p: np.ndarray, n_bins: int = 10) -> list[dict]:
    """Reliability table on equal-count (quantile) bins."""
    order = np.argsort(p, kind="stable")
    bins = np.array_split(order, n_bins)
    rows = []
    for i, idx in enumerate(bins):
        if len(idx) == 0:
            continue
        rows.append({
            "bin": i + 1,
            "count": int(len(idx)),
            "mean_predicted": round(float(p[idx].mean()), 4),
            "observed_rate": round(float(y[idx].mean()), 4),
            "p_min": round(float(p[idx].min()), 4),
            "p_max": round(float(p[idx].max()), 4),
        })
    return rows


def _calibration_slope(y: np.ndarray, p: np.ndarray, iters: int = 50) -> tuple[float, float]:
    """Unpenalised logistic regression y ~ a + b * logit(p), fitted by Newton-Raphson.

    b (slope) ~ 1 and a (intercept) ~ 0 indicate good calibration.
    """
    eps = 1e-6
    pc = np.clip(p, eps, 1 - eps)
    X = np.column_stack([np.ones_like(pc), np.log(pc / (1 - pc))])
    beta = np.array([0.0, 1.0])
    for _ in range(iters):
        mu = 1 / (1 + np.exp(-(X @ beta)))
        w = mu * (1 - mu)
        H = X.T @ (X * w[:, None]) + 1e-9 * np.eye(2)
        step = np.linalg.solve(H, X.T @ (y - mu))
        beta = beta + step
        if np.abs(step).max() < 1e-10:
            break
    return float(beta[0]), float(beta[1])


def calibration_summary(y: np.ndarray, p: np.ndarray) -> dict:
    table = calibration_table(y, p)
    counts = np.array([r["count"] for r in table])
    gaps = np.array([abs(r["mean_predicted"] - r["observed_rate"]) for r in table])
    ece = float((counts * gaps).sum() / counts.sum())
    eps = 1e-6
    slope, intercept = float("nan"), float("nan")
    if len(np.unique(y)) == 2:
        intercept, slope = _calibration_slope(y, p)
    return {
        "brier_score": round(float(brier_score_loss(y, p)), 4),
        "brier_score_no_skill": round(float(y.mean() * (1 - y.mean())), 4),
        "log_loss": round(float(log_loss(y, np.clip(p, eps, 1 - eps), labels=[0, 1])), 4),
        "expected_calibration_error": round(ece, 4),
        "mean_predicted": round(float(p.mean()), 4),
        "observed_rate": round(float(y.mean()), 4),
        "calibration_slope": round(slope, 3),
        "calibration_intercept": round(intercept, 3),
        "reliability_table": table,
    }


def classification_metrics(y: np.ndarray, p: np.ndarray, threshold: float) -> dict:
    y = np.asarray(y).astype(int)
    p = np.asarray(p, dtype=float)
    pred = (p >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    two_classes = len(np.unique(y)) == 2
    return {
        "n": int(len(y)),
        "positives": int(y.sum()),
        "prevalence": round(float(y.mean()), 4),
        "threshold": threshold,
        "roc_auc": round(float(roc_auc_score(y, p)), 4) if two_classes else None,
        "pr_auc": round(float(average_precision_score(y, p)), 4) if two_classes else None,
        "accuracy": round(float(accuracy_score(y, pred)), 4),
        "precision": round(float(precision_score(y, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y, pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y, pred, zero_division=0)), 4),
        "predicted_positive_rate": round(float(pred.mean()), 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "calibration": calibration_summary(y, p),
    }
