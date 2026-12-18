"""Risk model service: artifact loading at startup, prediction and SHAP explanation."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

from app.core.config import SERVICE_ROOT
from app.explainability.reason_codes import DISPLAY_NAMES, reason_for
from app.explainability.shap_explainer import ExplanationError, ShapExplainer, grouped_contributions
from app.scoring.artifacts import LoadedModel, ModelArtifactError, load_artifact
from app.scoring.feature_contract import CATEGORICAL_FEATURES, NUMERIC_FEATURES, encode_records
from app.scoring.risk_bands import RiskBands, risk_score

logger = logging.getLogger(__name__)

DECISION_SUPPORT_NOTICE = (
    "Decision-support information for agricultural credit officers. This is NOT an automated lending decision: "
    "it does not approve or reject any loan. Final decisions require officer review under the lender's policy."
)
SYNTHETIC_DISCLAIMER = (
    "Model trained on synthetic data with proxy outcome labels (90+ DPD or restructuring of a synthetic loan). "
    "Synthetic NDVI inputs are simulated satellite proxies, not Sentinel-2 observations. The score does not "
    "establish real-world borrower creditworthiness."
)
EXPLANATION_NOTE = (
    "Contributions are SHAP values in log-odds relative to the model's average estimate on training data. They "
    "describe how each input moved this model's estimate (association within synthetic data), not causes of "
    "default. Positive = increases estimated risk; negative = protective."
)


class ModelNotReadyError(RuntimeError):
    pass


def public_path(value: str | Path) -> str:
    """A path safe to return to API clients: relative to the service root (or just the folder name), never an
    absolute host path that would reveal the machine's directory layout or user name (Phase 9 hardening)."""
    p = Path(value)
    if not p.is_absolute():
        return p.as_posix()
    try:
        return p.resolve().relative_to(SERVICE_ROOT.resolve()).as_posix()
    except ValueError:
        return p.name


class RiskModelService:
    def __init__(self, artifact_dir: Path | str, version: str | None = None, bands: RiskBands | None = None,
                 top_n: int = 5, min_abs_contribution: float = 0.01) -> None:
        self.artifact_dir = Path(artifact_dir)
        self.version = version or None
        self.bands = bands or RiskBands()
        self.top_n = top_n
        self.min_abs_contribution = min_abs_contribution
        self.loaded: LoadedModel | None = None
        self.explainer: ShapExplainer | None = None
        self.error: str | None = "not loaded"

    # -- lifecycle ---------------------------------------------------------------

    def load(self) -> bool:
        """Load the configured artifact. Never raises; failures are recorded in ``self.error``."""
        try:
            loaded = load_artifact(self.artifact_dir, self.version)
            explainer = ShapExplainer(loaded.model)
        except ModelArtifactError as exc:
            self.loaded, self.explainer, self.error = None, None, str(exc)
            logger.warning("Risk model unavailable: %s", exc)
            return False
        except Exception as exc:  # defensive: any unexpected failure leaves the service not-ready
            self.loaded, self.explainer, self.error = None, None, f"Unexpected load failure: {exc}"
            logger.exception("Risk model failed to load")
            return False
        self.loaded, self.explainer, self.error = loaded, explainer, None
        logger.info("Risk model %s loaded from %s", loaded.version, loaded.directory)
        return True

    @property
    def ready(self) -> bool:
        return self.loaded is not None and self.explainer is not None

    def health(self) -> dict:
        return {
            "status": "ready" if self.ready else "unavailable",
            "model_loaded": self.ready,
            "model_version": self.loaded.version if self.ready else None,
            "artifact_dir": public_path(self.artifact_dir),
            "detail": None if self.ready else self.error,
        }

    def _require(self) -> LoadedModel:
        if not self.ready:
            raise ModelNotReadyError(self.error or "model not loaded")
        assert self.loaded is not None
        return self.loaded

    def info(self) -> dict:
        m = self._require().metadata
        sel = m["metrics"]["selected"]

        def brief(x: dict) -> dict:
            keys = ("n", "prevalence", "roc_auc", "pr_auc", "accuracy", "precision", "recall", "f1",
                    "threshold", "confusion_matrix")
            return {**{k: x[k] for k in keys}, "brier_score": x["calibration"]["brier_score"],
                    "expected_calibration_error": x["calibration"]["expected_calibration_error"]}

        return {
            "model_name": m["model_name"],
            "model_version": m["model_version"],
            "model_type": m["model_type"],
            "algorithm": m["algorithm"],
            "trained_at_utc": m["trained_at_utc"],
            "training_dataset": {**m["dataset"], **({"dataset_dir": public_path(m["dataset"]["dataset_dir"])}
                                                    if m["dataset"].get("dataset_dir") else {})},
            "feature_count": m["feature_count"],
            "feature_names": m["feature_names"],
            "prediction_point": m["prediction_point"],
            "target_definition": m["target_definition"],
            "classification_threshold": m["classification_threshold"],
            "risk_bands": self.bands.describe(),
            "split": {k: {kk: v[kk] for kk in ("districts", "parcels", "prevalence")}
                      for k, v in m["split"]["summary"].items()},
            "evaluation_metrics": {"cv_out_of_fold_train": brief(sel["cv_out_of_fold_train"]),
                                   "validation": brief(sel["validation"]), "test": brief(sel["test"])},
            "model_selection": m["model_selection"],
            "synthetic_data_warning": m["synthetic_data_warning"],
            "decision_support_notice": DECISION_SUPPORT_NOTICE,
        }

    # -- prediction ---------------------------------------------------------------

    def predict(self, records: list[dict]) -> list[dict]:
        """Score validated records. Raises ModelNotReadyError or ExplanationError (never fabricates)."""
        loaded = self._require()
        assert self.explainer is not None
        if not records:
            return []
        X = encode_records(records)
        proba = loaded.model.predict_proba(X)
        if not np.isfinite(proba).all():
            raise ExplanationError("Model produced a non-finite probability")
        contrib = self.explainer.contributions(X)
        reference = loaded.metadata["reason_reference"]
        return [self._explain_one(rec, float(p), contrib.values[i], contrib.base_value, reference, loaded.version)
                for i, (rec, p) in enumerate(zip(records, proba, strict=True))]

    def _explain_one(self, rec: dict, p: float, values_row: np.ndarray, base: float, reference: dict[str, dict],
                     version: str) -> dict:
        grouped = grouped_contributions(values_row)
        items = []
        for feat, c in grouped.items():
            value = rec[feat]
            if feat in NUMERIC_FEATURES:
                value = float(value)
            items.append({"feature": feat, "display_name": DISPLAY_NAMES.get(feat, feat), "value": value,
                          "contribution": round(c, 5), "direction": "increases_risk" if c > 0 else "reduces_risk"})
        significant = [i for i in items if abs(i["contribution"]) >= self.min_abs_contribution]
        risk = sorted((i for i in significant if i["contribution"] > 0), key=lambda i: -i["contribution"])
        protective = sorted((i for i in significant if i["contribution"] < 0), key=lambda i: i["contribution"])
        top_risk, top_prot = risk[: self.top_n], protective[: self.top_n]

        reasons = []
        for item in top_risk + top_prot:
            r = reason_for(item["feature"], item["value"], item["contribution"], reference, self.min_abs_contribution)
            if r is not None:
                reasons.append(r)
        if not reasons:
            raise ExplanationError("No supported reason code could be derived from the model contributions")

        return {
            "parcel_id": rec.get("parcel_id"),
            "model_version": version,
            "predicted_probability": round(p, 6),
            "risk_score": risk_score(p),
            "risk_band": self.bands.band(p),
            "risk_band_thresholds": {"medium_min": self.bands.medium_min, "high_min": self.bands.high_min},
            "top_risk_contributors": top_risk,
            "protective_contributors": top_prot,
            "reason_codes": reasons,
            "feature_contributions": dict(sorted(((k, round(v, 5)) for k, v in grouped.items()),
                                                 key=lambda kv: -abs(kv[1]))),
            "base_value_log_odds": round(base, 5),
            "explanation_method": "SHAP TreeExplainer (exact TreeSHAP), log-odds; one-hot groups summed",
            "explanation_note": EXPLANATION_NOTE,
            "decision_support_notice": DECISION_SUPPORT_NOTICE,
            "synthetic_data_disclaimer": SYNTHETIC_DISCLAIMER,
        }


__all__ = ["RiskModelService", "ModelNotReadyError", "ExplanationError", "CATEGORICAL_FEATURES"]
