"""Phase 5: integrated farm risk assessment (service, compatibility checks, API, batch, storage)."""

from __future__ import annotations

import hashlib
import json
import logging
import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.assessment.compatibility import NON_INPUT_FIELDS
from app.assessment.service import FarmAssessmentService, parcel_ref
from app.explainability.shap_explainer import ExplanationError
from app.indicators.engine import IndicatorEngine
from app.indicators.model_input import REQUIRED_FEATURES
from app.indicators.providers.vector import VectorAccessProvider
from app.indicators.seasons import HISTORY_SEASONS, OUTCOME_SEASON
from app.indicators.store import IndicatorStore
from app.schemas.assessment import FarmAssessmentRequest
from app.scoring.feature_contract import MODEL_FEATURES, encode_records
from app.scoring.risk_bands import risk_score
from app.scoring.service import RiskModelService
from app.storage.repository import InMemoryResultRepository, ResultRepository
from tests.indicator_fixtures import parcel_wkt_wgs84
from tests.test_indicator_api import supplied_payload
from tests.test_indicator_engine import clean_parcel

URL = "/api/v1/assessment/farm"
SECTIONS = ("crop_vegetation_health", "seasonal_ndvi", "irrigation", "rainfall_drought", "temperature_heat_stress",
            "market_road_access")


# ── helpers / fixtures ────────────────────────────────────────────────────────


def loan_for(provider, pid: str) -> dict:
    lt = provider.loan_terms(pid)
    return {"loan_amount_inr": lt.loan_amount_inr, "loan_to_sof_ratio": lt.loan_to_sof_ratio}


def body_for(provider, pid: str, **extra) -> dict:
    return {"parcel_id": pid, "loan_terms": loan_for(provider, pid), **extra}


def supplied_body(provider, pid: str, method: str | None = "road_network") -> dict:
    """Fully caller-supplied assessment request (no provider records used)."""
    p = supplied_payload(provider, pid, new_id="FARM-ASSESS-1")
    p.pop("loan_terms")
    p["market"] = {k: v for k, v in p["market"].items() if v is not None}
    if method:
        p["market"]["distance_to_market_method"] = method
    return {**p, "loan_terms": loan_for(provider, pid)}


def logit(p: float) -> float:
    return math.log(p / (1 - p))


@pytest.fixture(scope="module")
def pid(synthetic_provider) -> str:
    return clean_parcel(synthetic_provider)


@pytest.fixture(scope="module")
def repo() -> InMemoryResultRepository:
    return InMemoryResultRepository(100, name="assessment_results")


@pytest.fixture(scope="module")
def client(risk_service, indicator_engine, repo) -> TestClient:
    from main import create_app

    with TestClient(create_app(risk_service, indicator_engine, repo)) as c:
        yield c


@pytest.fixture()
def service(risk_service, indicator_engine) -> FarmAssessmentService:
    return FarmAssessmentService(indicator_engine, risk_service, InMemoryResultRepository(50), max_batch_size=5)


@pytest.fixture(scope="module")
def completed(client, synthetic_provider, pid) -> dict:
    r = client.post(URL, json=body_for(synthetic_provider, pid))
    assert r.status_code == 200, r.text
    return r.json()


# ── successful end-to-end assessment ──────────────────────────────────────────


class TestCompletedAssessment:
    def test_status_and_sections(self, completed: dict) -> None:
        assert completed["status"] == "completed" and completed["error"] is None
        assert not [i for i in completed["issues"] if i["severity"] == "blocking"]
        for key in ("parcel", "loan_terms", "agricultural_indicators", "model_input_validation", "risk_prediction",
                    "explainability", "data_provenance", "agricultural_intelligence",
                    "benchmark_registry_version", "disclaimers"):
            assert completed[key], key
        assert set(completed["agricultural_indicators"]) == set(SECTIONS)
        assert all(s["status"] == "ok" for s in completed["agricultural_indicators"].values())

    def test_parcel_information(self, completed: dict, synthetic_provider, pid) -> None:
        p = completed["parcel"]
        assert p["parcel_id"] == pid and p["geometry_valid"] is True and p["geometry_type"] == "Polygon"
        assert p["farm_area_ha"] == synthetic_provider.parcel(pid).declared_area_ha
        assert p["farm_area_basis"] == "recorded_farm_area_ha" and p["held_by_record_provider"] is True
        assert p["geodesic_area_ha"] < p["farm_area_ha"]  # Phase 2 spherical sizing, documented

    def test_indicator_content(self, completed: dict) -> None:
        ind = completed["agricultural_indicators"]
        assert "ndvi_mean_5s" in ind["seasonal_ndvi"]["values"] and len(ind["seasonal_ndvi"]["seasons"]) == 5
        assert "vigour_mean_5s" in ind["crop_vegetation_health"]["values"]
        assert "drought_index_max" in ind["rainfall_drought"]["values"]
        assert "heat_stress_days_mean" in ind["temperature_heat_stress"]["values"]
        assert "water_availability_index" in ind["irrigation"]["values"]
        assert ind["market_road_access"]["distance_to_market_method"] == "road_network"

    def test_prediction(self, completed: dict, risk_service) -> None:
        rp = completed["risk_prediction"]
        p = rp["predicted_high_risk_probability"]
        assert 0 <= p <= 1 and rp["risk_score"] == risk_score(p) and 0 <= rp["risk_score"] <= 100
        assert rp["risk_band"] == risk_service.bands.band(p)
        assert rp["model_version"] == risk_service.loaded.version
        assert rp["model_name"] == risk_service.loaded.metadata["model_name"]

    def test_explanation(self, completed: dict) -> None:
        ex = completed["explainability"]
        assert ex["reason_codes"] and ex["shap_values"]
        assert all(c["contribution"] > 0 for c in ex["top_risk_increasing_contributors"])
        assert all(c["contribution"] < 0 for c in ex["top_protective_contributors"])
        assert ex["consistency"]["passed"] and ex["consistency"]["shap_additive"]

    def test_matches_direct_prediction_with_one_indicator_calculation(self, risk_service, indicator_engine,
                                                                      synthetic_provider, pid, monkeypatch) -> None:
        calls = []
        original = indicator_engine.calculate
        monkeypatch.setattr(indicator_engine, "calculate", lambda *a, **k: calls.append(1) or original(*a, **k))
        svc = FarmAssessmentService(indicator_engine, risk_service, InMemoryResultRepository(5))
        res = svc.assess(FarmAssessmentRequest(**body_for(synthetic_provider, pid)))
        assert len(calls) == 1
        direct = risk_service.predict([res["model_input_validation"]["features"]])[0]
        assert res["risk_prediction"]["predicted_high_risk_probability"] == direct["predicted_probability"]
        assert res["explainability"]["shap_values"] == direct["feature_contributions"]

    def test_model_loaded_once_not_per_request(self, risk_service, service, synthetic_provider, pid,
                                               monkeypatch) -> None:
        monkeypatch.setattr(risk_service, "load", lambda: pytest.fail("model must not be reloaded per request"))
        assert service.assess(FarmAssessmentRequest(**body_for(synthetic_provider, pid)))["status"] == "completed"

    def test_agricultural_intelligence_block(self, completed: dict) -> None:
        ai = completed["agricultural_intelligence"]
        assert ai["registry_version"] == completed["benchmark_registry_version"]
        assert ai["district_code"], "synthetic Phase 2 parcels carry a district_code on their record"
        assert ai["summary"]["total"] == len(ai["benchmarks"]) == len(ai["findings"])
        kinds = {f["finding"] for f in ai["findings"]}
        assert kinds.issubset({"YES", "NO", "INSUFFICIENT_EVIDENCE"})
        # Every benchmark row has a source id and a reason, and advertises the illustrative flag
        for row in ai["benchmarks"]:
            assert row["source"]["id"] and isinstance(row["source"]["is_illustrative"], bool)
            assert row["reason"]
        # Evidence quality carries factors with weights that sum to 1
        eq = ai["evidence_quality"]
        assert 0 <= eq["score"] <= 100
        assert eq["classification"] in {"HIGH", "MODERATE", "LOW", "INSUFFICIENT"}
        assert abs(sum(eq["factor_weights"].values()) - 1.0) < 1e-9
        # Red flags are a prioritised list (critical before moderate), no informational entries
        severities = [f["severity"] for f in ai["red_flags"]]
        order = {"critical": 5, "high": 4, "moderate": 3, "low": 2, "informational": 1}
        assert all(severities[i] == severities[i] for i in range(len(severities)))
        assert all(order[severities[i]] >= order[severities[i + 1]] for i in range(len(severities) - 1))
        assert all(s != "informational" for s in severities)
        # The Phase 2 synthetic data must not silently be labelled a real-world source
        assert all(f["is_illustrative_benchmark"] for f in ai["red_flags"])

    def test_disclaimers(self, completed: dict) -> None:
        d = completed["disclaimers"]
        assert "NOT an automated lending decision" in d["decision_support"]
        assert "not verified real-world agricultural evidence" in d["synthetic_data"]
        assert "SYNTHETIC" in d["this_assessment"]
        assert "ROC-AUC" in d["model_performance"]
        assert not {"approve", "reject", "decision"} & set(completed["risk_prediction"])


# ── model input checks ────────────────────────────────────────────────────────


class TestModelInputChecks:
    def test_feature_order_and_count(self, completed: dict) -> None:
        mv = completed["model_input_validation"]
        assert mv["status"] == "passed" and list(mv["features"]) == list(REQUIRED_FEATURES)
        assert list(encode_records([mv["features"]]).columns) == MODEL_FEATURES and mv["expected_encoded_features"] == 59
        names = {c["name"]: c for c in mv["checks"]}
        for n in ("required_features_present_and_valid", "feature_names_and_order", "loaded_model_feature_schema",
                  "no_identifier_location_or_outcome_inputs", "prediction_point", "market_distance_definition"):
            assert names[n]["passed"] and names[n]["blocking"], n

    def test_no_identifier_or_outcome_inputs(self, completed: dict) -> None:
        assert not set(completed["model_input_validation"]["features"]) & NON_INPUT_FIELDS

    def test_prediction_point(self, completed: dict) -> None:
        check = next(c for c in completed["model_input_validation"]["checks"] if c["name"] == "prediction_point")
        assert check["data"]["observation_seasons"] == list(HISTORY_SEASONS)
        assert check["data"]["financed_season"] == OUTCOME_SEASON

    def test_feature_schema_mismatch_withholds_score(self, service, risk_service, synthetic_provider, pid,
                                                     monkeypatch) -> None:
        monkeypatch.setitem(risk_service.loaded.metadata, "feature_names", list(reversed(MODEL_FEATURES)))
        res = service.assess(FarmAssessmentRequest(**body_for(synthetic_provider, pid)))
        assert res["status"] == "partially_available" and res["error"]["code"] == "FEATURE_SCHEMA_MISMATCH"
        assert res["risk_prediction"] is None and res["explainability"] is None

    def test_area_basis_for_supplied_boundary(self, service, synthetic_provider, pid) -> None:
        body = body_for(synthetic_provider, pid, boundary_wkt=synthetic_provider.parcel(pid).boundary_wkt)
        res = service.assess(FarmAssessmentRequest(**body))
        assert res["parcel"]["farm_area_basis"] == "geodesic_boundary_area"
        assert res["parcel"]["farm_area_ha"] == res["parcel"]["geodesic_area_ha"]
        assert "geodesic_boundary_area" in res["loan_terms"]["loan_amount_per_ha_basis"]

    def test_ratio_derived_from_scale_of_finance(self, service, synthetic_provider, pid) -> None:
        lt = synthetic_provider.loan_terms(pid)
        body = {"parcel_id": pid, "loan_terms": {"loan_amount_inr": lt.loan_amount_inr,
                                                 "scale_of_finance_inr_ha": lt.scale_of_finance_inr_ha}}
        res = service.assess(FarmAssessmentRequest(**body))
        assert res["status"] == "completed"
        assert res["loan_terms"]["loan_to_sof_ratio"] == pytest.approx(lt.loan_to_sof_ratio, abs=0.01)
        assert "scale_of_finance_inr_ha" in res["loan_terms"]["loan_to_sof_ratio_basis"]

    def test_inconsistent_loan_terms(self, client, synthetic_provider, pid) -> None:
        lt = synthetic_provider.loan_terms(pid)
        body = {"parcel_id": pid, "loan_terms": {"loan_amount_inr": lt.loan_amount_inr,
                                                 "loan_to_sof_ratio": lt.loan_to_sof_ratio * 1.5,
                                                 "scale_of_finance_inr_ha": lt.scale_of_finance_inr_ha}}
        b = client.post(URL, json=body).json()
        assert b["status"] == "partially_available" and b["error"]["code"] == "INVALID_MODEL_INPUT"
        assert b["risk_prediction"] is None


# ── failed / partial assessments ──────────────────────────────────────────────


class TestFailedAndPartial:
    def test_unknown_parcel(self, client, synthetic_provider) -> None:
        r = client.post(URL, json={"parcel_id": "NO-SUCH-PARCEL", "loan_terms": {"loan_amount_inr": 50000,
                                                                                 "loan_to_sof_ratio": 0.9}})
        b = r.json()
        assert r.status_code == 404 and b["status"] == "failed" and b["error"]["code"] == "PARCEL_NOT_FOUND"
        assert b["risk_prediction"] is None and b["agricultural_indicators"] is None and b["disclaimers"]

    def test_invalid_geometry(self, client, synthetic_provider, pid) -> None:
        r = client.post(URL, json=body_for(synthetic_provider, pid, boundary_wkt="POLYGON((0 0, 1 1, 1 0, 0 1, 0 0))"))
        b = r.json()
        assert r.status_code == 422 and b["status"] == "failed" and b["error"]["code"] == "INVALID_GEOMETRY"
        assert any("Self-intersection" in d for d in b["error"]["details"]) and b["risk_prediction"] is None

    @pytest.mark.parametrize("loan_terms", [
        None,
        {"loan_amount_inr": 50000},                                        # neither ratio nor scale of finance
        {"loan_to_sof_ratio": 0.9},                                        # no amount
        {"loan_amount_inr": -5, "loan_to_sof_ratio": 0.9},
        {"loan_amount_inr": 50000, "loan_to_sof_ratio": 0.9, "financed_season": "KHARIF_2024"},
        {"loan_amount_inr": 50000, "loan_to_sof_ratio": 0.9, "financed_crop": "FALLOW"},
        {"loan_amount_inr": 50000, "loan_to_sof_ratio": 0.9, "target_high_risk": 1},
    ])
    def test_missing_or_invalid_loan_information(self, client, pid, loan_terms) -> None:
        body = {"parcel_id": pid} if loan_terms is None else {"parcel_id": pid, "loan_terms": loan_terms}
        assert client.post(URL, json=body).status_code == 422

    @pytest.mark.parametrize("body", [{"parcel_id": "bad id!"}, {"parcel_id": "X", "unexpected": 1}, {}])
    def test_invalid_request(self, client, body) -> None:
        body.setdefault("loan_terms", {"loan_amount_inr": 1000, "loan_to_sof_ratio": 1})
        assert client.post(URL, json=body).status_code == 422

    def test_insufficient_indicators_for_new_parcel(self, client) -> None:
        r = client.post(URL, json={"parcel_id": "NEW-FARM-1", "boundary_wkt": parcel_wkt_wgs84(),
                                   "loan_terms": {"loan_amount_inr": 60000, "scale_of_finance_inr_ha": 45000}})
        b = r.json()
        assert r.status_code == 200 and b["status"] == "partially_available"
        assert b["error"]["code"] == "INSUFFICIENT_INDICATOR_DATA"
        assert b["risk_prediction"] is None and b["explainability"] is None
        assert b["parcel"]["geometry_valid"] and b["parcel"]["farm_area_basis"] == "geodesic_boundary_area"
        assert "ndvi_mean_5s" in b["model_input_validation"]["missing_features"]
        assert b["agricultural_indicators"]["seasonal_ndvi"]["status"] == "unavailable"
        assert b["data_provenance"]["indicator_groups"]["seasonal_ndvi"]["missing_values"]

    def test_incomplete_supplied_ndvi_is_not_filled(self, client, synthetic_provider, pid) -> None:
        body = supplied_body(synthetic_provider, pid)
        for k in ("ndvi_mean", "ndvi_min", "ndvi_max", "ndvi_std"):
            body["ndvi_seasons"][2][k] = None
        b = client.post(URL, json=body).json()
        assert b["status"] == "partially_available" and b["error"]["code"] == "INSUFFICIENT_INDICATOR_DATA"
        assert b["risk_prediction"] is None
        prov = b["data_provenance"]["indicator_groups"]["seasonal_ndvi"]
        assert prov["source_type"] == "user_supplied" and not prov["coverage_sufficient"]

    def test_model_unavailable(self, tmp_path, indicator_engine, synthetic_provider, pid) -> None:
        from main import create_app

        with TestClient(create_app(RiskModelService(tmp_path / "no-models"), indicator_engine)) as c:
            b = c.post(URL, json=body_for(synthetic_provider, pid)).json()
            health = c.get("/api/v1/assessment/health").json()
        assert b["status"] == "partially_available" and b["error"]["code"] == "MODEL_UNAVAILABLE"
        assert b["agricultural_indicators"] and b["risk_prediction"] is None and b["explainability"] is None
        assert health["status"] == "degraded" and not health["model"]["model_loaded"]

    def test_shap_failure_withholds_score(self, service, risk_service, synthetic_provider, pid, monkeypatch) -> None:
        def boom(_records):
            raise ExplanationError("TreeSHAP failed")

        monkeypatch.setattr(risk_service, "predict", boom)
        res = service.assess(FarmAssessmentRequest(**body_for(synthetic_provider, pid)))
        assert res["status"] == "partially_available" and res["error"]["code"] == "EXPLANATION_FAILED"
        assert res["risk_prediction"] is None and res["explainability"] is None

    def test_inconsistent_explanation_withholds_score(self, service, risk_service, synthetic_provider, pid,
                                                      monkeypatch) -> None:
        original = risk_service.predict

        def tampered(records):
            out = original(records)
            out[0]["feature_contributions"] = {k: v + 0.5 for k, v in out[0]["feature_contributions"].items()}
            return out

        monkeypatch.setattr(risk_service, "predict", tampered)
        res = service.assess(FarmAssessmentRequest(**body_for(synthetic_provider, pid)))
        assert res["status"] == "partially_available" and res["error"]["code"] == "EXPLANATION_FAILED"
        assert res["risk_prediction"] is None

    def test_unexpected_prediction_error(self, service, risk_service, synthetic_provider, pid, monkeypatch) -> None:
        monkeypatch.setattr(risk_service, "predict", lambda _r: 1 / 0)
        res = service.assess(FarmAssessmentRequest(**body_for(synthetic_provider, pid)))
        assert res["status"] == "partially_available" and res["error"]["code"] == "PREDICTION_FAILED"
        assert res["risk_prediction"] is None


# ── road-distance compatibility ───────────────────────────────────────────────


class TestRoadDistanceCompatibility:
    def test_supplied_straight_line_rejected(self, client, synthetic_provider, pid) -> None:
        b = client.post(URL, json=supplied_body(synthetic_provider, pid, method="straight_line")).json()
        assert b["status"] == "partially_available" and b["error"]["code"] == "INCOMPATIBLE_FEATURE_SOURCE"
        assert b["risk_prediction"] is None
        assert b["agricultural_indicators"]["market_road_access"]["distance_to_market_method"] == "straight_line"

    def test_supplied_without_method_rejected(self, client, synthetic_provider, pid) -> None:
        b = client.post(URL, json=supplied_body(synthetic_provider, pid, method=None)).json()
        assert b["error"]["code"] == "INCOMPATIBLE_FEATURE_SOURCE" and b["risk_prediction"] is None

    def test_supplied_road_network_accepted_as_unverified(self, client, synthetic_provider, pid) -> None:
        b = client.post(URL, json=supplied_body(synthetic_provider, pid)).json()
        assert b["status"] == "completed"
        check = next(c for c in b["model_input_validation"]["checks"] if c["name"] == "market_distance_definition")
        assert "unverified" in check["detail"]
        assert b["data_provenance"]["indicator_groups"]["market_road_access"]["source_type"] == "user_supplied"

    def test_vector_layer_straight_line_never_used_as_road_distance(self, tmp_path: Path, risk_service,
                                                                    synthetic_provider, pid) -> None:
        lon, lat = 75.70, 30.95
        meta = {"name": "fixture-layers", "is_synthetic": True}
        (tmp_path / "m.geojson").write_text(json.dumps({"type": "FeatureCollection", "kshetrapal_metadata": meta,
            "features": [{"type": "Feature", "properties": {"market_id": "MKT-A"},
                          "geometry": {"type": "Point", "coordinates": [lon, lat + 0.09]}}]}), encoding="utf-8")
        (tmp_path / "r.geojson").write_text(json.dumps({"type": "FeatureCollection", "kshetrapal_metadata": meta,
            "features": [{"type": "Feature", "properties": {"road_id": "R1", "road_type": "PAVED_ALL_WEATHER"},
                          "geometry": {"type": "LineString", "coordinates": [[lon + 0.02, lat - 0.1],
                                                                             [lon + 0.02, lat + 0.1]]}}]}),
            encoding="utf-8")
        vec = VectorAccessProvider(tmp_path / "m.geojson", tmp_path / "r.geojson")
        assert vec.load(), vec.error
        svc = FarmAssessmentService(IndicatorEngine(synthetic=synthetic_provider, vector=vec), risk_service,
                                    InMemoryResultRepository(5))
        body = supplied_body(synthetic_provider, pid)
        body.pop("market")
        body["boundary_wkt"] = parcel_wkt_wgs84()
        res = svc.assess(FarmAssessmentRequest(**body))
        assert res["status"] == "partially_available" and res["error"]["code"] == "INCOMPATIBLE_FEATURE_SOURCE"
        assert res["risk_prediction"] is None
        prov = res["data_provenance"]["indicator_groups"]["market_road_access"]
        assert prov["source"].startswith("vector_access:fixture-layers")
        assert any("Straight-line" in x for x in prov["limitations"])


# ── provenance ───────────────────────────────────────────────────────────────


class TestProvenance:
    def test_every_group_has_provenance(self, completed: dict) -> None:
        groups = completed["data_provenance"]["indicator_groups"]
        assert set(groups) == set(SECTIONS)
        for name, g in groups.items():
            for key in ("source", "source_type", "is_synthetic", "observation_period", "coverage",
                        "coverage_sufficient", "missing_values", "imputed", "imputed_items", "warnings",
                        "limitations"):
                assert key in g, (name, key)
            assert g["is_synthetic"] is True and g["source_type"] == "synthetic"
            assert g["source"].startswith("kshetrapal_phase2_synthetic:")
            assert any("ynthetic" in x for x in g["limitations"])
        assert groups["seasonal_ndvi"]["observation_period"] == list(HISTORY_SEASONS)
        assert completed["data_provenance"]["summary"]["uses_synthetic_data"] is True
        assert completed["data_provenance"]["parcel_geometry"]["is_synthetic"] is True

    def test_synthetic_ndvi_never_called_satellite(self, completed: dict) -> None:
        g = completed["data_provenance"]["indicator_groups"]["seasonal_ndvi"]
        assert any("NOT Sentinel-2" in x for x in g["limitations"])
        assert not any(gr["is_synthetic"] is False for gr in completed["data_provenance"]["indicator_groups"].values())

    def test_imputed_values_flagged(self, service, synthetic_provider) -> None:
        pid = next(p for p in synthetic_provider._parcels
                   if any(w.rainfall_imputed for w in synthetic_provider.weather_seasons(p)))
        res = service.assess(FarmAssessmentRequest(**body_for(synthetic_provider, pid)))
        rain = res["data_provenance"]["indicator_groups"]["rainfall_drought"]
        assert rain["imputed"] and rain["imputed_items"] and rain["imputation_method"]
        assert not res["data_provenance"]["indicator_groups"]["temperature_heat_stress"]["imputed"]

    def test_supplied_data_labelled_unverified(self, client, synthetic_provider, pid) -> None:
        b = client.post(URL, json=supplied_body(synthetic_provider, pid)).json()
        for g in b["data_provenance"]["indicator_groups"].values():
            assert g["source_type"] == "user_supplied" and g["is_synthetic"] is None
            assert any("not verified" in x for x in g["limitations"])
        assert "not verified" in b["disclaimers"]["this_assessment"]
        assert b["loan_terms"]["provenance"]["source_type"] == "user_supplied"


# ── consistency ──────────────────────────────────────────────────────────────


class TestBandAndExplanationConsistency:
    def test_over_several_parcels(self, service, synthetic_provider, risk_service) -> None:
        pids = list(synthetic_provider._parcels)[:25]
        bands = set()
        for p in pids:
            res = service.assess(FarmAssessmentRequest(**body_for(synthetic_provider, p)))
            assert res["status"] == "completed", res["error"]
            rp, ex = res["risk_prediction"], res["explainability"]
            prob = rp["predicted_high_risk_probability"]
            bands.add(rp["risk_band"])
            assert rp["risk_band"] == risk_service.bands.band(prob) and rp["risk_score"] == round(prob * 100)
            total = sum(ex["shap_values"].values()) + ex["base_value_log_odds"]
            assert total == pytest.approx(logit(prob), abs=2e-3)
            risk = [c["contribution"] for c in ex["top_risk_increasing_contributors"]]
            assert risk == sorted(risk, reverse=True)
            cited = {c["feature"] for c in ex["top_risk_increasing_contributors"] + ex["top_protective_contributors"]}
            assert {r["feature"] for r in ex["reason_codes"]} <= cited
        assert len(bands) >= 2


# ── batch ────────────────────────────────────────────────────────────────────


class TestBatch:
    def test_mixed_results(self, client, synthetic_provider, pid) -> None:
        items = [body_for(synthetic_provider, pid),
                 {"parcel_id": "bad id!", "loan_terms": {"loan_amount_inr": 1, "loan_to_sof_ratio": 1}},
                 {"parcel_id": "NO-SUCH-PARCEL", "loan_terms": {"loan_amount_inr": 1, "loan_to_sof_ratio": 1}},
                 {"parcel_id": "NEW-FARM-2", "boundary_wkt": parcel_wkt_wgs84(),
                  "loan_terms": {"loan_amount_inr": 60000, "loan_to_sof_ratio": 1.0}},
                 {"parcel_id": pid},
                 "not an object"]
        r = client.post(URL + "/batch", json={"items": items})
        assert r.status_code == 200
        b = r.json()
        assert b["overall_status"] == "partial_success"
        assert b["summary"] == {"total": 6, "completed": 1, "partially_available": 1, "failed": 4}
        res = b["results"]
        assert [x["index"] for x in res] == list(range(6))
        assert res[0]["status"] == "completed" and res[0]["risk_prediction"]
        assert res[1]["error"]["code"] == "INVALID_REQUEST" and res[1]["parcel_id"] == "bad id!"
        assert res[2]["error"]["code"] == "PARCEL_NOT_FOUND"
        assert res[3]["status"] == "partially_available" and res[3]["risk_prediction"] is None
        assert res[4]["error"]["code"] == "INVALID_REQUEST"
        assert any(d["loc"] == ["loan_terms"] for d in res[4]["error"]["details"])
        assert res[5]["error"]["code"] == "INVALID_REQUEST" and res[5]["parcel_id"] is None
        assert all(x["risk_prediction"] is None for x in res[1:])
        assert b["disclaimers"]

    def test_all_completed_and_all_failed(self, client, synthetic_provider) -> None:
        pids = list(synthetic_provider._parcels)[:3]
        b = client.post(URL + "/batch", json={"items": [body_for(synthetic_provider, p) for p in pids]}).json()
        assert b["overall_status"] == "all_completed" and b["summary"]["completed"] == 3
        assert [x["parcel_id"] for x in b["results"]] == pids
        b = client.post(URL + "/batch", json={"items": [{"parcel_id": "x"}, {}]}).json()
        assert b["overall_status"] == "all_failed"

    def test_limits(self, client, synthetic_provider, pid) -> None:
        from app.core.config import settings

        too_many = [body_for(synthetic_provider, pid)] * (settings.assessment_max_batch_size + 1)
        assert client.post(URL + "/batch", json={"items": too_many}).status_code == 422
        assert client.post(URL + "/batch", json={"items": []}).status_code == 422

    def test_service_limit_and_unexpected_item_failure(self, service, synthetic_provider, pid, monkeypatch) -> None:
        with pytest.raises(ValueError, match="exceeds"):
            service.assess_batch([{}] * 6)
        original = service.assess_raw
        monkeypatch.setattr(service, "assess_raw",
                            lambda item: 1 / 0 if item.get("parcel_id") == "BOOM" else original(item))
        b = service.assess_batch([{"parcel_id": "BOOM"}, body_for(synthetic_provider, pid)])
        assert b["results"][0]["error"]["code"] == "INTERNAL_ERROR"
        assert b["results"][1]["status"] == "completed" and b["overall_status"] == "partial_success"


# ── storage ──────────────────────────────────────────────────────────────────


class TestStorage:
    def test_repository_interface(self) -> None:
        with pytest.raises(TypeError):
            ResultRepository()  # abstract
        assert issubclass(InMemoryResultRepository, ResultRepository) and isinstance(IndicatorStore(), ResultRepository)

    def test_in_memory_copies_lru_and_description(self) -> None:
        repo = InMemoryResultRepository(2, name="t")
        doc = {"a": {"b": 1}}
        repo.put("k1", doc)
        doc["a"]["b"] = 2
        got = repo.get("k1")
        assert got == {"a": {"b": 1}}
        got["a"]["b"] = 3
        assert repo.get("k1") == {"a": {"b": 1}}
        repo.put("k2", {})
        repo.get("k1")          # k1 most recently used
        repo.put("k3", {})      # evicts k2
        assert repo.get("k2") is None and repo.get("k1") is not None and len(repo) == 2
        d = repo.describe()
        assert d["durable"] is False and d["shared_across_workers"] is False and "lost on restart" in d["note"]

    def test_custom_repository_can_be_injected(self, risk_service, indicator_engine, synthetic_provider, pid) -> None:
        class DictRepo(ResultRepository):
            def __init__(self) -> None:
                self.data: dict = {}

            def put(self, key, document) -> None:
                self.data[key] = json.loads(json.dumps(document))

            def get(self, key):
                return self.data.get(key)

            def __len__(self) -> int:
                return len(self.data)

            def describe(self) -> dict:
                return {"backend": "dict_test", "durable": False}

        repo = DictRepo()
        svc = FarmAssessmentService(indicator_engine, risk_service, repo)
        res = svc.assess(FarmAssessmentRequest(**body_for(synthetic_provider, pid)))
        assert res["assessment_id"] in repo.data and res["storage"]["backend"] == "dict_test"
        assert svc.get(res["assessment_id"])["risk_prediction"] == res["risk_prediction"]

    def test_get_stored_assessment(self, client, completed: dict) -> None:
        r = client.get(f"/api/v1/assessment/{completed['assessment_id']}")
        assert r.status_code == 200
        b = r.json()
        assert b["risk_prediction"] == completed["risk_prediction"]
        assert b["storage"]["retrieval"] == "stored_result" and b["storage"]["durable"] is False
        assert client.get("/api/v1/assessment/" + "0" * 32).status_code == 404
        assert client.get("/api/v1/assessment/not-an-id").status_code == 422

    def test_store_result_false_and_failed_not_stored(self, client, repo, synthetic_provider, pid) -> None:
        before = len(repo)
        b = client.post(URL, json=body_for(synthetic_provider, pid, store_result=False)).json()
        assert b["status"] == "completed" and b["storage"] is None and len(repo) == before
        f = client.post(URL, json={"parcel_id": "NO-SUCH", "loan_terms": {"loan_amount_inr": 1,
                                                                          "loan_to_sof_ratio": 1}}).json()
        assert len(repo) == before
        assert client.get(f"/api/v1/assessment/{f['assessment_id']}").status_code == 404


# ── health, logging, artifacts ───────────────────────────────────────────────


class TestOperational:
    def test_health(self, client) -> None:
        b = client.get("/api/v1/assessment/health").json()
        assert b["status"] == "ready" and b["model"]["model_loaded"] and b["storage"]["durable"] is False
        assert b["max_batch_size"] >= 1

    def test_logs_contain_no_sensitive_values(self, service, synthetic_provider, pid, caplog) -> None:
        body = body_for(synthetic_provider, pid)
        with caplog.at_level(logging.INFO, logger="app.assessment.service"):
            service.assess(FarmAssessmentRequest(**body))
        text = caplog.text
        assert "status=completed" in text and parcel_ref(pid) in text
        assert pid not in text and str(body["loan_terms"]["loan_amount_inr"]) not in text
        assert "POLYGON" not in text

    def test_model_artifacts_unchanged(self, trained, service, synthetic_provider) -> None:
        _, out = trained

        def digest() -> dict:
            return {p.as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.rglob("*"))
                    if p.is_file()}

        before = digest()
        for p in list(synthetic_provider._parcels)[:5]:
            service.assess(FarmAssessmentRequest(**body_for(synthetic_provider, p)))
        assert digest() == before

    def test_existing_endpoints_still_work(self, client, synthetic_provider, pid) -> None:
        assert client.get("/api/v1/risk/health").status_code == 200
        assert client.post("/api/v1/indicators/calculate", json={"parcel_id": pid}).status_code == 200


# ── Phase 1: agricultural indicator integration & data modes ─────────────────


class TestAgriculturalIndicatorIntegration:
    def _grouped_payload(self, provider, pid: str) -> dict:
        base = supplied_body(provider, pid)
        return {
            "parcel_id": "NEW-FARM-001",
            "data_mode": "real_supplied",
            "boundary_wkt": base["boundary_wkt"],
            "soil_type": base["soil_type"],
            "loan_terms": base["loan_terms"],
            "agricultural_indicators": {
                "schema_version": "1.0",
                "data_source": "field_officer_survey",
                "observation_timestamp": "2023-11-15T10:30:00Z",
                "vegetation": {
                    "ndvi_unit": "ndvi_index",
                    "observation_date": "2023-11-01",
                    "data_source": "user_supplied_ndvi",
                    "ndvi_seasons": [{**s, "observation_date": "2023-10-15"} for s in base["ndvi_seasons"]],
                    "crop_seasons": base["crop_seasons"],
                },
                "weather": {
                    "rainfall_unit": "mm",
                    "temperature_unit": "celsius",
                    "observation_date": "2023-11-01",
                    "weather_seasons": base["weather_seasons"],
                },
                "irrigation": {
                    **base["irrigation"],
                    "irrigation_source": "state_canal_registry",
                    "observation_date": "2023-11-01",
                },
                "market": {
                    **base["market"],
                    "market_available": True,
                    "distance_unit": "km",
                    "observation_date": "2023-11-01",
                },
            },
        }

    def test_synthetic_demonstration_mode_and_reproducibility(self, client, synthetic_provider, pid) -> None:
        r1 = client.post(URL, json=body_for(synthetic_provider, pid, data_mode="synthetic_demonstration"))
        r2 = client.post(URL, json=body_for(synthetic_provider, pid, data_mode="synthetic_demonstration"))
        assert r1.status_code == 200 and r2.status_code == 200
        b1, b2 = r1.json(), r2.json()
        assert b1["status"] == "completed"
        assert b1["data_mode"] == "synthetic_demonstration"
        assert b1["prediction_available"] is True
        assert b1["data_completeness"]["completeness_pct"] == 100.0
        assert b1["risk_prediction"] == b2["risk_prediction"]
        assert b1["explainability"]["shap_values"] == b2["explainability"]["shap_values"]

    def test_synthetic_demonstration_rejects_supplied_override_and_unknown_parcel(
            self, client, synthetic_provider, pid) -> None:
        payload = self._grouped_payload(synthetic_provider, pid)
        payload["parcel_id"] = pid
        payload["data_mode"] = "synthetic_demonstration"
        r = client.post(URL, json=payload)
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "INVALID_INDICATOR_INPUT"

        r_unknown = client.post(URL, json={
            "parcel_id": "NON-SYN-PARCEL",
            "data_mode": "synthetic_demonstration",
            "loan_terms": loan_for(synthetic_provider, pid),
        })
        assert r_unknown.status_code == 404
        assert r_unknown.json()["error"]["code"] == "PARCEL_NOT_FOUND"

    def test_new_parcel_with_complete_grouped_indicators_scores_with_shap_additivity(
            self, client, synthetic_provider, pid) -> None:
        payload = self._grouped_payload(synthetic_provider, pid)
        r = client.post(URL, json=payload)
        assert r.status_code == 200, r.text
        b = r.json()
        assert b["status"] == "completed"
        assert b["data_mode"] == "real_supplied"
        assert b["prediction_available"] is True
        assert b["missing_indicator_groups"] == []
        assert len(b["available_indicator_groups"]) == 4
        assert b["data_completeness"]["completeness_pct"] == 100.0
        assert b["data_completeness"]["encoded_features_total"] == 59
        assert b["data_provenance"]["summary"]["uses_synthetic_data"] is False
        assert b["data_provenance"]["summary"]["uses_unverified_supplied_data"] is True

        # Verify 59-feature contract compatibility and TreeSHAP additivity
        features = b["model_input_validation"]["features"]
        assert list(encode_records([features]).columns) == MODEL_FEATURES
        p = b["risk_prediction"]["predicted_high_risk_probability"]
        shap = b["explainability"]["shap_values"]
        base_val = b["explainability"]["base_value_log_odds"]
        assert abs(sum(shap.values()) + base_val - logit(p)) <= 2e-3

    def test_new_parcel_with_missing_indicators_returns_partial_without_fabrication(
            self, client, synthetic_provider, pid) -> None:
        payload = self._grouped_payload(synthetic_provider, pid)
        del payload["agricultural_indicators"]["weather"]
        del payload["agricultural_indicators"]["market"]
        r = client.post(URL, json=payload)
        assert r.status_code == 200, r.text
        b = r.json()
        assert b["status"] == "partially_available"
        assert b["prediction_available"] is False
        assert b["risk_prediction"] is None
        assert b["explainability"] is None
        assert set(b["missing_indicator_groups"]) == {"weather_drought", "market_access"}
        assert set(b["available_indicator_groups"]) == {"vegetation", "irrigation"}
        assert b["data_completeness"]["completeness_pct"] == 50.0
        assert len(b["model_input_validation"]["missing_features"]) > 0

    def test_real_supplied_mode_never_falls_back_to_synthetic_for_synthetic_parcel(
            self, client, synthetic_provider, pid) -> None:
        r = client.post(URL, json={
            "parcel_id": pid,
            "data_mode": "real_supplied",
            "boundary_wkt": parcel_wkt_wgs84(),
            "loan_terms": loan_for(synthetic_provider, pid),
        })
        assert r.status_code == 200
        b = r.json()
        assert b["status"] == "partially_available"
        assert b["prediction_available"] is False
        assert b["data_provenance"]["summary"]["uses_synthetic_data"] is False

    def test_invalid_dates_units_and_arbitrary_feature_vectors_rejected(
            self, client, synthetic_provider, pid) -> None:
        # Invalid calendar date
        bad_date = self._grouped_payload(synthetic_provider, pid)
        bad_date["agricultural_indicators"]["observation_timestamp"] = "2023-02-30"
        assert client.post(URL, json=bad_date).status_code == 422

        # Invalid unit
        bad_unit = self._grouped_payload(synthetic_provider, pid)
        bad_unit["agricultural_indicators"]["weather"]["rainfall_unit"] = "inches"
        assert client.post(URL, json=bad_unit).status_code == 422

        # Invalid observation value (ndvi_min > ndvi_max)
        bad_ndvi = self._grouped_payload(synthetic_provider, pid)
        bad_ndvi["agricultural_indicators"]["vegetation"]["ndvi_seasons"][0]["ndvi_min"] = 0.9
        assert client.post(URL, json=bad_ndvi).status_code == 422

        # Arbitrary client-supplied feature vector rejected
        arbitrary = self._grouped_payload(synthetic_provider, pid)
        arbitrary["features"] = {"ndvi_mean_5s": 0.5}
        assert client.post(URL, json=arbitrary).status_code == 422
