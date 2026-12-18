"""Phase 3 – SHAP explanations, reason codes, risk scores and bands."""

from __future__ import annotations

import numpy as np
import pytest

from app.explainability.reason_codes import CATEGORICAL_REASONS, NUMERIC_REASONS, reason_for
from app.explainability.shap_explainer import ExplanationError, ShapExplainer
from app.scoring.feature_contract import CATEGORICAL_FEATURES, MODEL_FEATURES, NUMERIC_FEATURES, encode_records
from app.scoring.risk_bands import RiskBands, risk_score

REF = {"drought_exposure_seasons": {"median": 1.0, "min": 0.0, "max": 4.0},
       "irrigation_reliability": {"median": 0.6, "min": 0.0, "max": 1.0},
       "fallow_seasons": {"median": 0.0, "min": 0.0, "max": 3.0}}


class TestShap:
    def test_additivity_and_native_agreement(self, risk_service, sample_records) -> None:
        X = encode_records(sample_records[:200])
        explainer: ShapExplainer = risk_service.explainer
        c = explainer.contributions(X)
        model = risk_service.loaded.model
        np.testing.assert_allclose(c.base_value + c.values.sum(axis=1), model.predict_margin(X), atol=1e-3)
        if model.algorithm == "xgboost":
            import xgboost as xgb

            native = model.booster.predict(xgb.DMatrix(X, feature_names=MODEL_FEATURES), pred_contribs=True)
        else:
            native = model.booster.predict(X, pred_contrib=True)
        np.testing.assert_allclose(c.values, native[:, :-1], atol=1e-4)

    def test_grouped_contributions_preserve_total(self, risk_service, sample_records) -> None:
        res = risk_service.predict(sample_records[:20])
        X = encode_records(sample_records[:20])
        margins = risk_service.loaded.model.predict_margin(X)
        for r, m in zip(res, margins, strict=True):
            assert set(r["feature_contributions"]) == set(NUMERIC_FEATURES) | set(CATEGORICAL_FEATURES)
            assert r["base_value_log_odds"] + sum(r["feature_contributions"].values()) == pytest.approx(m, abs=2e-3)

    def test_additivity_failure_raises(self, risk_service, sample_records, monkeypatch) -> None:
        explainer = risk_service.explainer
        monkeypatch.setattr(explainer, "expected_value", explainer.expected_value + 1.0)
        with pytest.raises(ExplanationError):
            explainer.contributions(encode_records(sample_records[:3]))


class TestPredictionsExplained:
    def test_every_prediction_has_supported_reasons(self, risk_service, sample_records) -> None:
        res = risk_service.predict(sample_records)
        assert len(res) == len(sample_records)
        for r in res:
            assert r["reason_codes"], r["parcel_id"]
            assert all(c["contribution"] > 0 for c in r["top_risk_contributors"])
            assert all(c["contribution"] < 0 for c in r["protective_contributors"])
            for rc in r["reason_codes"]:
                assert (rc["contribution"] > 0) == (rc["direction"] == "increases_risk")
                assert r["feature_contributions"][rc["feature"]] == pytest.approx(rc["contribution"], abs=1e-3)
            assert 0 <= r["risk_score"] <= 100
            assert r["risk_band"] in {"Low", "Medium", "High"}

    def test_reason_codes_come_from_model_contributions(self, risk_service, sample_records) -> None:
        """Reasons change when inputs change – they are not hard-coded."""
        base = dict(sample_records[0])
        a = risk_service.predict([base])[0]
        worse = {**base, "loan_to_sof_ratio": 1.75, "loan_amount_per_ha": base["loan_amount_per_ha"] * 2}
        b = risk_service.predict([worse])[0]
        assert b["predicted_probability"] != a["predicted_probability"]
        assert b["feature_contributions"]["loan_to_sof_ratio"] > a["feature_contributions"]["loan_to_sof_ratio"]

    def test_top_n_respected(self, risk_service, sample_records) -> None:
        for r in risk_service.predict(sample_records[:50]):
            assert len(r["top_risk_contributors"]) <= risk_service.top_n
            assert len(r["protective_contributors"]) <= risk_service.top_n


class TestReasonCodeMapping:
    def test_mapping_covers_all_features(self) -> None:
        assert set(NUMERIC_REASONS) == set(NUMERIC_FEATURES)
        assert set(CATEGORICAL_REASONS) == set(CATEGORICAL_FEATURES)
        for feat, cats in CATEGORICAL_FEATURES.items():
            assert set(CATEGORICAL_REASONS[feat].directions) == set(cats)

    def test_risk_reason_requires_risky_value(self) -> None:
        r = reason_for("drought_exposure_seasons", 3, 0.2, REF, 0.01)
        assert r and r["direction"] == "increases_risk" and "drought" in r["text"].lower()
        assert reason_for("drought_exposure_seasons", 0, 0.2, REF, 0.01) is None  # value does not support

    def test_protective_reason(self) -> None:
        r = reason_for("irrigation_reliability", 0.9, -0.15, REF, 0.01)
        assert r and r["direction"] == "reduces_risk"
        assert reason_for("irrigation_reliability", 0.3, -0.15, REF, 0.01) is None

    def test_best_extreme_text(self) -> None:
        r = reason_for("fallow_seasons", 0, -0.05, REF, 0.01)
        assert r and r["text"] == "No fallow seasons in the history"

    def test_small_contribution_ignored(self) -> None:
        assert reason_for("drought_exposure_seasons", 3, 0.001, REF, 0.01) is None

    def test_categorical_direction_enforced(self) -> None:
        assert reason_for("irrigation_type", "NONE", 0.3, REF, 0.01)["text"] == "Irrigation source: None"
        assert reason_for("irrigation_type", "NONE", -0.3, REF, 0.01) is None
        assert reason_for("irrigation_type", "TUBEWELL", 0.3, REF, 0.01) is None
        assert reason_for("irrigation_type", "TUBEWELL", -0.3, REF, 0.01)["direction"] == "reduces_risk"
        assert reason_for("primary_crop", "COTTON", 0.2, REF, 0.01)["direction"] == "increases_risk"

    def test_unknown_feature_no_reason(self) -> None:
        assert reason_for("not_a_feature", 1.0, 1.0, REF, 0.01) is None


class TestRiskBands:
    def test_band_assignment(self) -> None:
        b = RiskBands(0.15, 0.30)
        assert [b.band(p) for p in (0.0, 0.149, 0.15, 0.299, 0.30, 0.99)] == \
            ["Low", "Low", "Medium", "Medium", "High", "High"]

    @pytest.mark.parametrize("m,h", [(0.3, 0.2), (0.0, 0.5), (0.2, 1.0), (0.2, 0.2)])
    def test_invalid_thresholds(self, m: float, h: float) -> None:
        with pytest.raises(ValueError):
            RiskBands(m, h)

    def test_risk_score(self) -> None:
        assert risk_score(0.0) == 0 and risk_score(1.0) == 100 and risk_score(0.236) == 24
        with pytest.raises(ValueError):
            risk_score(1.2)

    def test_configured_bands_used_by_service(self, risk_service, sample_records) -> None:
        r = risk_service.predict(sample_records[:1])[0]
        assert r["risk_band"] == risk_service.bands.band(r["predicted_probability"])
        assert r["risk_score"] == round(r["predicted_probability"] * 100)
