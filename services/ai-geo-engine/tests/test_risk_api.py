"""Phase 3 – risk model API endpoints."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.explainability.shap_explainer import ExplanationError


def _payload(rec: dict) -> dict:
    return dict(rec)


class TestModelEndpoints:
    def test_risk_health_ready(self, risk_client: TestClient) -> None:
        r = risk_client.get("/api/v1/risk/health")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ready" and body["model_loaded"] and body["model_version"]

    def test_model_info(self, risk_client: TestClient, trained) -> None:
        r = risk_client.get("/api/v1/model/info")
        assert r.status_code == 200
        info = r.json()
        result, _ = trained
        assert info["model_version"] == result.model_version
        assert info["feature_count"] == len(info["feature_names"]) == 59
        assert info["training_dataset"]["model_features_parquet_sha256"]
        assert "SYNTHETIC" in info["synthetic_data_warning"]
        assert "NOT an automated lending decision" in info["decision_support_notice"]
        for split in ("cv_out_of_fold_train", "validation", "test"):
            assert "roc_auc" in info["evaluation_metrics"][split]
        assert info["trained_at_utc"]

    def test_model_info_and_health_expose_no_absolute_host_paths(self, risk_client: TestClient, trained) -> None:
        # Phase 9: model info reaches the browser through the Core API; it must not reveal the host's file layout
        for body in (risk_client.get("/api/v1/model/info").json(), risk_client.get("/api/v1/risk/health").json()):
            text = json.dumps(body)
            assert not re.search(r'"(?:[A-Za-z]:[\\/]|/(?:home|Users|tmp|var|private)/)', text), text[:300]


class TestPublicPath:
    def test_relative_inside_service_and_name_only_outside(self) -> None:
        from app.core.config import SERVICE_ROOT
        from app.scoring.service import public_path
        assert public_path(SERVICE_ROOT / "data" / "synthetic" / "pilot") == "data/synthetic/pilot"
        assert public_path("models") == "models"
        outside = Path(SERVICE_ROOT.anchor) / "elsewhere" / "secret-user" / "pilot"
        assert public_path(outside) == "pilot"


class TestPredict:
    def test_valid_prediction(self, risk_client: TestClient, sample_records) -> None:
        r = risk_client.post("/api/v1/risk/predict", json=_payload(sample_records[0]))
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["parcel_id"] == sample_records[0]["parcel_id"]
        assert 0 <= body["predicted_probability"] <= 1
        assert body["risk_score"] == round(body["predicted_probability"] * 100)
        assert body["risk_band"] in {"Low", "Medium", "High"}
        assert body["reason_codes"]
        assert "synthetic" in body["synthetic_data_disclaimer"].lower()
        assert "NOT an automated lending decision" in body["decision_support_notice"]
        assert not {"approved", "rejected", "decision"} & set(body)

    def test_parcel_id_optional(self, risk_client: TestClient, sample_records) -> None:
        p = _payload(sample_records[1])
        p.pop("parcel_id")
        r = risk_client.post("/api/v1/risk/predict", json=p)
        assert r.status_code == 200 and r.json()["parcel_id"] is None

    @pytest.mark.parametrize("mutation", [
        {"ndvi_mean_5s": 3.0},
        {"irrigation_reliability": -0.1},
        {"tmax_mean_c": "hot"},
        {"soil_type": "CLAY"},
        {"district_code": "LDH"},  # location identifiers are not accepted
        {"farm_area_ha": 2.0},  # excluded feature
        {"parcel_id": "bad id with spaces"},
    ])
    def test_invalid_payloads_rejected(self, risk_client: TestClient, sample_records, mutation: dict) -> None:
        r = risk_client.post("/api/v1/risk/predict", json={**_payload(sample_records[0]), **mutation})
        assert r.status_code == 422
        assert r.json()["error"] == "Validation error"

    def test_missing_field_rejected(self, risk_client: TestClient, sample_records) -> None:
        p = _payload(sample_records[0])
        p.pop("vigour_mean_5s")
        assert risk_client.post("/api/v1/risk/predict", json=p).status_code == 422

    @pytest.mark.parametrize("mutation", [
        {"irrigation_type": "NONE"},  # but irrigation_available may be true
        {"cropped_seasons": 5, "fallow_seasons": 2},
        {"severe_drought_seasons": 5, "drought_exposure_seasons": 1},
        {"ndvi_min_5s": 0.9, "ndvi_mean_5s": 0.4, "ndvi_max_5s": 0.95},
    ])
    def test_inconsistent_payloads_rejected(self, risk_client: TestClient, sample_records, mutation: dict) -> None:
        base = next(r for r in sample_records if r["irrigation_available"])
        r = risk_client.post("/api/v1/risk/predict", json={**_payload(base), **mutation})
        assert r.status_code == 422
        assert any(d["type"] == "inconsistent_features" for d in r.json()["detail"])

    def test_explanation_failure_returns_controlled_error(self, risk_client: TestClient, risk_service,
                                                          sample_records, monkeypatch) -> None:
        def boom(_X):
            raise ExplanationError("simulated failure")

        monkeypatch.setattr(risk_service.explainer, "contributions", boom)
        r = risk_client.post("/api/v1/risk/predict", json=_payload(sample_records[0]))
        assert r.status_code == 500
        assert "Explanation generation failed" in r.json()["error"]
        assert "predicted_probability" not in r.text


class TestBatch:
    def test_mixed_batch(self, risk_client: TestClient, sample_records) -> None:
        bad = {**_payload(sample_records[1]), "ndvi_mean_5s": 9}
        r = risk_client.post("/api/v1/risk/predict/batch",
                             json={"records": [_payload(sample_records[0]), bad, _payload(sample_records[2])]})
        assert r.status_code == 200
        body = r.json()
        assert (body["total"], body["succeeded"], body["failed"]) == (3, 2, 1)
        assert [x["status"] for x in body["results"]] == ["ok", "error", "ok"]
        assert body["results"][1]["errors"][0]["loc"] == ["ndvi_mean_5s"]
        assert body["results"][1]["parcel_id"] == sample_records[1]["parcel_id"]
        assert body["results"][0]["result"]["reason_codes"]

    def test_batch_matches_single(self, risk_client: TestClient, sample_records) -> None:
        recs = [_payload(r) for r in sample_records[:10]]
        batch = risk_client.post("/api/v1/risk/predict/batch", json={"records": recs}).json()
        single = risk_client.post("/api/v1/risk/predict", json=recs[3]).json()
        assert batch["results"][3]["result"]["predicted_probability"] == single["predicted_probability"]

    def test_empty_batch_rejected(self, risk_client: TestClient) -> None:
        assert risk_client.post("/api/v1/risk/predict/batch", json={"records": []}).status_code == 422

    def test_batch_size_limit(self, risk_client: TestClient, sample_records, monkeypatch) -> None:
        monkeypatch.setattr(settings, "max_batch_size", 2)
        r = risk_client.post("/api/v1/risk/predict/batch",
                             json={"records": [_payload(x) for x in sample_records[:3]]})
        assert r.status_code == 422 and "MAX_BATCH_SIZE" in r.json()["error"]


class TestMissingModel:
    @pytest.fixture()
    def missing_client(self, tmp_path: Path) -> TestClient:
        from app.scoring.service import RiskModelService
        from main import create_app

        with TestClient(create_app(RiskModelService(tmp_path / "no_models"))) as c:
            yield c

    def test_health_reports_unavailable(self, missing_client: TestClient) -> None:
        r = missing_client.get("/api/v1/risk/health")
        assert r.status_code == 503
        body = r.json()
        assert body["status"] == "unavailable" and not body["model_loaded"] and "python -m app.training" in body["detail"]

    def test_endpoints_return_503(self, missing_client: TestClient, sample_records) -> None:
        assert missing_client.get("/api/v1/model/info").status_code == 503
        assert missing_client.post("/api/v1/risk/predict", json=_payload(sample_records[0])).status_code == 503
        assert missing_client.post("/api/v1/risk/predict/batch",
                                   json={"records": [_payload(sample_records[0])]}).status_code == 503

    def test_rest_of_api_still_works(self, missing_client: TestClient) -> None:
        assert missing_client.get("/health").status_code == 200
        assert missing_client.get("/api/v1/health").json()["status"] == "healthy"
