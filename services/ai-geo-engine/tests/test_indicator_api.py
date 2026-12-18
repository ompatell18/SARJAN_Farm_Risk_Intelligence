"""Phase 4 – /api/v1/indicators endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.indicators.seasons import HISTORY_SEASONS, OUTCOME_SEASON
from tests.indicator_fixtures import parcel_wkt_wgs84

VALID_WKT = "POLYGON((75.70 30.95, 75.701 30.95, 75.701 30.951, 75.70 30.951, 75.70 30.95))"


def supplied_payload(provider, pid: str, new_id: str = "FARM-API-1") -> dict:
    rec = provider.parcel(pid)
    irr = provider.irrigation(pid)
    loan = provider.loan_terms(pid)
    return {
        "parcel_id": new_id, "boundary_wkt": rec.boundary_wkt, "soil_type": rec.soil_type,
        "ndvi_seasons": [{"season_id": s.season_id, "ndvi_mean": s.ndvi_mean, "ndvi_min": s.ndvi_min,
                          "ndvi_max": s.ndvi_max, "ndvi_std": s.ndvi_std, "valid_observations": s.valid_observations}
                         for s in provider.ndvi_seasons(pid)],
        "crop_seasons": [{"season_id": c.season_id, "crop_type": c.crop_type} for c in provider.crop_seasons(pid)],
        "weather_seasons": [{"season_id": w.season_id, "rainfall_mm": w.rainfall_mm,
                             "rainfall_normal_mm": w.rainfall_normal_mm, "tmax_mean_c": w.tmax_mean_c,
                             "tmax_anomaly_c": w.tmax_anomaly_c, "heat_stress_days": w.heat_stress_days,
                             "drought_index": w.drought_index, "drought_severity_level": w.drought_severity_level}
                            for w in provider.weather_seasons(pid)],
        "irrigation": {"irrigation_available": irr.irrigation_available, "irrigation_type": irr.irrigation_type,
                       "irrigation_reliability": irr.irrigation_reliability,
                       "irrigated_area_fraction": irr.irrigated_area_fraction,
                       "seasonal_water_availability": irr.seasonal_water_availability},
        "market": provider.market(pid),
        "loan_terms": {"loan_to_sof_ratio": loan.loan_to_sof_ratio, "loan_amount_inr": loan.loan_amount_inr},
    }


@pytest.fixture(scope="module")
def clean_pid(synthetic_provider) -> str:
    from tests.test_indicator_engine import clean_parcel

    return clean_parcel(synthetic_provider)


class TestHealthAndGeometry:
    def test_health(self, indicator_client: TestClient) -> None:
        r = indicator_client.get("/api/v1/indicators/health")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ready" and body["geometry_processing"]
        names = {p["name"]: p for p in body["providers"]}
        syn = next(p for p in body["providers"] if p["kind"] == "synthetic_records")
        assert syn["available"] and syn["is_synthetic"] is True
        assert names["request_payload"]["is_synthetic"] is None
        assert body["real_data_sources_available"] == []

    def test_validate_valid(self, indicator_client: TestClient) -> None:
        r = indicator_client.post("/api/v1/indicators/geometry/validate",
                                  json={"boundary_wkt": VALID_WKT, "parcel_id": "P-1"})
        assert r.status_code == 200
        b = r.json()
        assert b["valid"] and b["geometry_type"] == "Polygon" and b["parcel_id"] == "P-1"
        assert 1.0 < b["area_ha"] < 1.1 and b["crs"]["output_epsg"] == 4326 and "geodesic" in b["area_method"]

    def test_validate_projected(self, indicator_client: TestClient) -> None:
        wkt = "POLYGON((500000 3400000, 500100 3400000, 500100 3400100, 500000 3400100, 500000 3400000))"
        b = indicator_client.post("/api/v1/indicators/geometry/validate",
                                  json={"boundary_wkt": wkt, "crs_epsg": 32643}).json()
        assert b["valid"] and b["crs"]["transformed_to_wgs84"] and b["utm_cross_check"]["area_ha"] == pytest.approx(1.0)

    def test_validate_invalid_returns_messages(self, indicator_client: TestClient) -> None:
        b = indicator_client.post("/api/v1/indicators/geometry/validate",
                                  json={"boundary_wkt": "POLYGON((75 30, 75.001 30.001, 75 30.001, 75.001 30, 75 30))"}
                                  ).json()
        assert b["valid"] is False and "Self-intersection" in b["errors"][0] and b["area_ha"] is None

    @pytest.mark.parametrize("body", [{}, {"boundary_wkt": ""}, {"boundary_wkt": VALID_WKT, "extra": 1},
                                      {"boundary_wkt": VALID_WKT, "crs_epsg": "x"}])
    def test_validate_request_validation(self, indicator_client: TestClient, body: dict) -> None:
        assert indicator_client.post("/api/v1/indicators/geometry/validate", json=body).status_code == 422


class TestCalculate:
    def test_synthetic_reference(self, indicator_client: TestClient, clean_pid: str) -> None:
        r = indicator_client.post("/api/v1/indicators/calculate", json={"parcel_id": clean_pid})
        assert r.status_code == 200, r.text
        b = r.json()
        assert b["retrieval"] == "calculated" and b["observation_seasons"] == list(HISTORY_SEASONS)
        assert set(b["indicators"]) == {"vegetation", "weather_drought", "irrigation", "market_access"}
        assert b["data_quality"]["overall_status"] == "complete" and b["data_quality"]["uses_synthetic_data"]
        assert b["model_input"]["status"] == "ready"
        assert b["model_compatibility"]["compatible_with_loaded_model"] is True
        assert b["model_compatibility"]["model_feature_count"] == 59
        assert b["limitations"]

    def test_model_input_accepted_by_risk_api(self, indicator_client: TestClient, clean_pid: str) -> None:
        feats = indicator_client.post("/api/v1/indicators/calculate",
                                      json={"parcel_id": clean_pid}).json()["model_input"]["features"]
        r = indicator_client.post("/api/v1/risk/predict", json={"parcel_id": clean_pid, **feats})
        assert r.status_code == 200 and r.json()["reason_codes"]

    def test_fully_supplied(self, indicator_client: TestClient, synthetic_provider, clean_pid: str) -> None:
        b = indicator_client.post("/api/v1/indicators/calculate",
                                  json=supplied_payload(synthetic_provider, clean_pid)).json()
        assert b["model_input"]["status"] == "ready"
        assert not b["data_quality"]["uses_synthetic_data"] and b["data_quality"]["uses_unverified_supplied_data"]
        ref = indicator_client.post("/api/v1/indicators/calculate", json={"parcel_id": clean_pid}).json()
        from tests.test_indicator_engine import assert_features_close

        assert_features_close(b["model_input"]["features"], ref["model_input"]["features"])

    def test_daily_temperatures(self, indicator_client: TestClient, synthetic_provider, clean_pid: str) -> None:
        p = supplied_payload(synthetic_provider, clean_pid)
        p["weather_seasons"][0].pop("heat_stress_days")
        p["weather_seasons"][0]["daily_tmax_c"] = [34.0] * 50 + [36.0] * 12  # Kharif threshold 35 C
        b = indicator_client.post("/api/v1/indicators/calculate", json=p).json()
        assert b["indicators"]["weather_drought"]["seasons"][0]["heat_stress_days"] == 12

    @pytest.mark.parametrize("mutate,fragment", [
        (lambda p: p["weather_seasons"].__setitem__(4, {**p["weather_seasons"][4], "season_id": OUTCOME_SEASON}),
         "outcome"),
        (lambda p: p["ndvi_seasons"].pop(), "missing seasons"),
        (lambda p: p["irrigation"].update(irrigation_type="NONE"), "irrigation_type is NONE"),
        (lambda p: p.update(boundary_wkt="POLYGON((75 30, 75.001 30.001, 75 30.001, 75.001 30, 75 30))"),
         "Self-intersection"),
    ])
    def test_invalid_inputs_422(self, indicator_client: TestClient, synthetic_provider, clean_pid: str,
                                mutate, fragment: str) -> None:
        p = supplied_payload(synthetic_provider, clean_pid)
        mutate(p)
        r = indicator_client.post("/api/v1/indicators/calculate", json=p)
        assert r.status_code == 422 and fragment in r.json()["error"], r.json()

    @pytest.mark.parametrize("body", [
        {"parcel_id": "bad id"},
        {"parcel_id": "P-1", "unknown_field": 1},
        {"parcel_id": "P-1", "soil_type": "CLAY"},
        {"parcel_id": "P-1", "ndvi_seasons": [{"season_id": "KHARIF_2021", "ndvi_mean": 1.5, "ndvi_min": 0,
                                               "ndvi_max": 1}]},
        {"parcel_id": "P-1", "ndvi_seasons": [{"season_id": "SUMMER_2021", "ndvi_mean": 0.5, "ndvi_min": 0.1,
                                               "ndvi_max": 0.7}]},
        {"parcel_id": "P-1", "sources": {"ndvi": "sentinel"}},
    ])
    def test_request_schema_validation(self, indicator_client: TestClient, body: dict) -> None:
        assert indicator_client.post("/api/v1/indicators/calculate", json=body).status_code == 422

    def test_geometry_only_parcel(self, indicator_client: TestClient) -> None:
        b = indicator_client.post("/api/v1/indicators/calculate",
                                  json={"parcel_id": "NEW-1", "boundary_wkt": parcel_wkt_wgs84()}).json()
        assert b["geometry"]["valid"] and b["model_input"]["status"] == "unavailable"
        assert b["data_quality"]["overall_status"] == "partial"

    def test_unknown_parcel_without_boundary(self, indicator_client: TestClient) -> None:
        r = indicator_client.post("/api/v1/indicators/calculate", json={"parcel_id": "NOBODY-1"})
        assert r.status_code == 422 and "boundary_wkt is required" in r.json()["error"]

    def test_raster_source_not_configured(self, indicator_client: TestClient, clean_pid: str) -> None:
        r = indicator_client.post("/api/v1/indicators/calculate",
                                  json={"parcel_id": clean_pid, "sources": {"ndvi": "raster"}})
        assert r.status_code == 422 and "not configured" in r.json()["error"]


class TestRetrieve:
    def test_stored_then_provider(self, indicator_client: TestClient, clean_pid: str, synthetic_provider) -> None:
        indicator_client.post("/api/v1/indicators/calculate", json={"parcel_id": "STORED-1",
                                                                    "boundary_wkt": parcel_wkt_wgs84()})
        assert indicator_client.get("/api/v1/indicators/STORED-1").json()["retrieval"] == "stored_result"
        other = list(synthetic_provider._parcels)[-1]
        r = indicator_client.get(f"/api/v1/indicators/{other}")
        assert r.status_code == 200 and r.json()["retrieval"] in ("calculated_from_provider_record", "stored_result")

    def test_not_found(self, indicator_client: TestClient) -> None:
        assert indicator_client.get("/api/v1/indicators/NEVER-SEEN-9").status_code == 404

    def test_bad_parcel_id(self, indicator_client: TestClient) -> None:
        assert indicator_client.get("/api/v1/indicators/" + "x" * 80).status_code == 422

    def test_existing_routes_still_work(self, indicator_client: TestClient) -> None:
        assert indicator_client.get("/api/v1/health").status_code == 200
        assert indicator_client.get("/api/v1/risk/health").status_code == 200
