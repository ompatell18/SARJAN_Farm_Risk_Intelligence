"""SHAP (TreeSHAP) contributions for the selected tree model."""

from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.scoring.artifacts import TreeModel
from app.scoring.feature_contract import MODEL_FEATURES, feature_groups

ADDITIVITY_TOLERANCE = 1e-3


class ExplanationError(RuntimeError):
    """Raised when a faithful explanation cannot be produced (never fabricated)."""


@dataclass
class Contributions:
    values: np.ndarray  # (n, n_features) log-odds contributions
    base_value: float  # expected model output (log-odds)
    margins: np.ndarray  # (n,) model log-odds


class ShapExplainer:
    def __init__(self, model: TreeModel) -> None:
        import shap

        self.model = model
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=UserWarning)
            self._explainer = shap.TreeExplainer(model.booster)
        # Base value: the booster's own TreeSHAP bias term (constant for every row). shap's
        # ``expected_value`` is estimated from node covers and can differ by ~1e-3 log-odds when
        # the model was trained with row subsampling, which would break local accuracy.
        probe = pd.DataFrame(np.zeros((1, len(MODEL_FEATURES))), columns=MODEL_FEATURES)
        if model.algorithm == "xgboost":
            import xgboost as xgb

            bias = model.booster.predict(xgb.DMatrix(probe, feature_names=MODEL_FEATURES), pred_contribs=True)
        else:
            bias = model.booster.predict(probe, pred_contrib=True)
        self.expected_value = float(np.asarray(bias)[0, -1])
        self.shap_library_expected_value = float(np.asarray(self._explainer.expected_value, dtype=float).reshape(-1)[-1])

    def contributions(self, X: pd.DataFrame) -> Contributions:
        X = X[MODEL_FEATURES]
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", category=UserWarning)
                if self.model.algorithm == "xgboost":
                    import xgboost as xgb

                    sv = self._explainer.shap_values(xgb.DMatrix(X, feature_names=MODEL_FEATURES))
                else:
                    sv = self._explainer.shap_values(X)
        except Exception as exc:  # pragma: no cover - defensive
            raise ExplanationError(f"SHAP computation failed: {exc}") from exc
        if isinstance(sv, list):  # older binary-classifier convention: [class0, class1]
            sv = sv[-1]
        values = np.asarray(sv, dtype=float)
        if values.shape != X.shape or not np.isfinite(values).all():
            raise ExplanationError(f"Unexpected SHAP output shape {values.shape} for input {X.shape}")

        margins = self.model.predict_margin(X)
        # Local accuracy: base value + contributions must reproduce the model's log-odds.
        gap = np.abs(self.expected_value + values.sum(axis=1) - margins)
        if (gap > ADDITIVITY_TOLERANCE).any():
            raise ExplanationError(f"SHAP additivity check failed (max gap {gap.max():.2e} log-odds)")
        return Contributions(values, self.expected_value, margins)


def grouped_contributions(values_row: np.ndarray) -> dict[str, float]:
    """Sum one-hot columns into their categorical feature so each input field has one contribution."""
    index = {name: i for i, name in enumerate(MODEL_FEATURES)}
    return {g.name: float(sum(values_row[index[c]] for c in g.columns)) for g in feature_groups()}
