"""Phase 4 – indicator orchestration, provenance, missing data and Phase 3 model compatibility."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.indicators.engine import IndicatorEngine, IndicatorRequest
from app.indicators.errors import GeometryValidationError, IndicatorInputError, ParcelNotFoundError
from app.indicators.irrigation import IrrigationRecord
from app.indicators.model_input import REQUIRED_FEATURES, build_model_input
from app.indicators.providers.base import LoanTerms
from app.indicators.providers.raster import RasterNDVIProvider
from app.indicators.providers.synthetic import SyntheticPhase2Provider
from app.indicators.providers.vector import VectorAccessProvider
from app.indicators.seasons import HISTORY_SEASONS, OUTCOME_SEASON
from app.indicators.store import IndicatorStore
from app.indicators.vegetation import CropSeason
from app.indicators.weather import WeatherSeason
from app.scoring.feature_contract import FORBIDDEN_COLUMNS, MODEL_FEATURES, encode_records
from tests.indicator_fixtures import parcel_wkt_wgs84, write_catalog


@pytest.fixture(scope="module")
def model_features(small_dataset_dir: Path) -> pd.DataFrame:
    return pd.read_parquet(small_dataset_dir / "processed" / "model_features.parquet")


def supplied_request(provider: SyntheticPhase2Provider, pid: str, new_id: str = "FARM-0001",
                     **overrides) -> IndicatorRequest:
    """A fully supplied (non-provider) request built from a synthetic parcel's records."""
    rec = provider.parcel(pid)
    loan = provider.loan_terms(pid)
    req = IndicatorRequest(
        parcel_id=new_id, boundary_wkt=rec.boundary_wkt, soil_type=rec.soil_type,
        ndvi_seasons=provider.ndvi_seasons(pid), crop_seasons=[CropSeason(c.season_id, c.crop_type)
                                                               for c in provider.crop_seasons(pid)],
        weather_seasons=provider.weather_seasons(pid), irrigation=provider.irrigation(pid),
        market=provider.market(pid), loan_terms=LoanTerms(loan.loan_to_sof_ratio, loan.loan_amount_inr))
    for k, v in overrides.items():
        setattr(req, k, v)
    return req


def assert_features_close(a: dict, b: dict) -> None:
    """Supplied NDVI is rounded to 4 dp, so vigour recomputed from it differs from the recorded value
    (Phase 2 divided the unrounded maximum) by up to ~1e-4.
    A supplied boundary is measured geodesically, while a synthetic parcel uses its recorded
    farm_area_ha (training definition), so loan_amount_per_ha differs by the ~0.5 % area gap."""
    assert list(a) == list(b)
    for k in a:
        if k == "loan_amount_per_ha":
            assert 0 < a[k] / b[k] - 1 < 0.01, (a[k], b[k])
            continue
        assert a[k] == pytest.approx(b[k], abs=2e-4) if isinstance(a[k], float) else a[k] == b[k], k


def clean_parcel(provider: SyntheticPhase2Provider) -> str:
    """A parcel with no imputed NDVI, vigour or rainfall."""
    for pid in provider._parcels:
        if not any(s.imputed for s in provider.ndvi_seasons(pid)) and \
                not any(w.rainfall_imputed for w in provider.weather_seasons(pid)) and \
                not any(c.vigour_imputed for c in provider.crop_seasons(pid)):
            return pid
    raise AssertionError("no clean parcel")


class TestModelCompatibility:
    def test_synthetic_parcels_reproduce_training_features(self, indicator_engine, model_features) -> None:
        sample = model_features.sample(300, random_state=0)
        rows = []
        for pid in sample["parcel_id"]:
            res = indicator_engine.calculate(IndicatorRequest(parcel_id=pid), store=False)
            assert res["model_input"]["status"] == "ready", res["model_input"]
            rows.append(res["model_input"]["features"])
        got = encode_records(rows)
        assert list(got.columns) == MODEL_FEATURES and got.shape[1] == 59
        ref = sample[MODEL_FEATURES].astype(float).reset_index(drop=True)
        diff = (got - ref).abs().max()
        exact = [f for f in MODEL_FEATURES if f != "loan_amount_per_ha"]
        assert (diff[exact] <= 2e-4).all(), diff[diff > 2e-4]
        # synthetic parcels use their recorded farm_area_ha, exactly as in training (2 dp rounding)
        assert diff["loan_amount_per_ha"] <= 0.01, diff["loan_amount_per_ha"]

    def test_area_basis_recorded_for_provider_geodesic_for_supplied(self, indicator_engine,
                                                                    synthetic_provider) -> None:
        pid = clean_parcel(synthetic_provider)
        rec = indicator_engine.calculate(IndicatorRequest(parcel_id=pid), store=False)
        assert rec["parcel_area"]["model_area_basis"] == "recorded_farm_area_ha"
        assert rec["parcel_area"]["model_area_ha"] == rec["parcel_area"]["recorded_area_ha"]
        assert -1 < rec["parcel_area"]["geodesic_vs_recorded_pct"] < 0
        sup = indicator_engine.calculate(IndicatorRequest(parcel_id=pid,
                                                          boundary_wkt=synthetic_provider.parcel(pid).boundary_wkt),
                                         store=False)
        assert sup["parcel_area"]["model_area_basis"] == "geodesic_boundary_area"
        assert sup["parcel_area"]["model_area_ha"] == sup["geometry"]["area_ha"]
        assert "geodesic_boundary_area" in sup["model_input"]["loan_amount_per_ha_basis"]

    def test_feature_names_types_and_no_identifiers(self, indicator_engine, model_features) -> None:
        feats = indicator_engine.calculate(IndicatorRequest(parcel_id=model_features["parcel_id"].iloc[0]),
                                           store=False)["model_input"]["features"]
        assert list(feats) == list(REQUIRED_FEATURES)
        assert not set(feats) & FORBIDDEN_COLUMNS
        assert not {"parcel_id", "farm_area_ha", "loan_amount_inr", "district_code"} & set(feats)
        assert isinstance(feats["irrigation_available"], bool)
        for f in ("poor_vigour_seasons", "cropped_seasons", "fallow_seasons", "crop_diversity_count",
                  "drought_exposure_seasons", "severe_drought_seasons"):
            assert isinstance(feats[f], int)

    def test_predictions_match_training_rows(self, indicator_engine, risk_service, model_features) -> None:
        from app.scoring.feature_contract import decode_rows

        sample = model_features.head(50)
        engine_rows = [indicator_engine.calculate(IndicatorRequest(parcel_id=p), store=False)["model_input"]["features"]
                       for p in sample["parcel_id"]]
        p_engine = np.array([r["predicted_probability"] for r in risk_service.predict(engine_rows)])
        p_train = np.array([r["predicted_probability"] for r in risk_service.predict(decode_rows(sample))])
        assert np.abs(p_engine - p_train).max() < 0.02

    def test_missing_indicator_gives_unavailable(self) -> None:
        values = {f: 0.5 for f in REQUIRED_FEATURES if f not in ("ndvi_mean_5s", "loan_to_sof_ratio",
                                                                  "loan_amount_per_ha")}
        out = build_model_input(values, soil_type="ALLUVIAL", loan=None, area_ha=1.0)
        assert out["status"] == "unavailable" and out["features"] is None
        assert "ndvi_mean_5s" in out["missing_features"] and "loan_to_sof_ratio" in out["missing_features"]

    def test_schema_violation_gives_invalid(self, indicator_engine, model_features) -> None:
        res = indicator_engine.calculate(IndicatorRequest(parcel_id=model_features["parcel_id"].iloc[0]), store=False)
        values = dict(res["model_input"]["features"])
        values["cropped_seasons"] = 5
        values["fallow_seasons"] = 3
        soil = values.pop("soil_type")
        out = build_model_input(values, soil_type=soil, loan=LoanTerms(values["loan_to_sof_ratio"],
                                                                       loan_amount_per_ha=values["loan_amount_per_ha"]),
                                area_ha=1.0)
        assert out["status"] == "invalid" and out["errors"]

    def test_model_artifacts_untouched(self, trained, indicator_engine, model_features) -> None:
        import hashlib

        result, out = trained

        def snapshot() -> dict:
            return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in out.rglob("*") if p.is_file()}

        before = snapshot()
        for pid in model_features["parcel_id"].head(20):
            indicator_engine.calculate(IndicatorRequest(parcel_id=pid), store=False)
        assert snapshot() == before


class TestProvenance:
    def test_synthetic_labels(self, indicator_engine, model_features) -> None:
        res = indicator_engine.calculate(IndicatorRequest(parcel_id=model_features["parcel_id"].iloc[1]), store=False)
        assert res["data_quality"]["uses_synthetic_data"] and not res["data_quality"]["uses_real_declared_data"]
        for g in res["indicators"].values():
            p = g["provenance"]
            assert p["is_synthetic"] is True and p["source_type"] == "synthetic"
            assert any("NOT satellite" in n for n in p["notes"])
            assert p["observation_period"]
        assert res["geometry"]["provenance"]["is_synthetic"] is True
        assert all(s["is_synthetic"] for s in res["sources"])
        text = json.dumps(res).lower()
        assert "sentinel-2 observation" not in text

    def test_supplied_data_is_unverified_not_synthetic_or_real(self, indicator_engine, synthetic_provider) -> None:
        pid = clean_parcel(synthetic_provider)
        res = indicator_engine.calculate(supplied_request(synthetic_provider, pid), store=False)
        for g in res["indicators"].values():
            assert g["provenance"]["source_type"] == "user_supplied" and g["provenance"]["is_synthetic"] is None
        assert res["data_quality"]["uses_unverified_supplied_data"] and not res["data_quality"]["uses_synthetic_data"]
        assert res["model_input"]["status"] == "ready"
        syn = indicator_engine.calculate(IndicatorRequest(parcel_id=pid), store=False)
        assert_features_close(res["model_input"]["features"], syn["model_input"]["features"])

    def test_imputed_values_flagged(self, indicator_engine, synthetic_provider) -> None:
        pid = next(p for p in synthetic_provider._parcels if any(s.imputed for s in synthetic_provider.ndvi_seasons(p))
                   or any(w.rainfall_imputed for w in synthetic_provider.weather_seasons(p)))
        res = indicator_engine.calculate(IndicatorRequest(parcel_id=pid), store=False)
        assert res["data_quality"]["imputed_values"]
        imputed_groups = [g for g in res["indicators"].values() if g["provenance"]["imputed"]]
        assert imputed_groups and all("synthetic dataset" in g["provenance"]["imputation_method"]
                                      for g in imputed_groups)

    def test_calculated_vs_recorded_methods(self, indicator_engine, model_features) -> None:
        res = indicator_engine.calculate(IndicatorRequest(parcel_id=model_features["parcel_id"].iloc[2]), store=False)
        assert res["indicators"]["vegetation"]["provenance"]["method"] == "calculated_from_recorded"
        assert res["indicators"]["market_access"]["provenance"]["method"] == "recorded"
        assert res["indicators"]["vegetation"]["related_sources"][0]["method"] == "recorded"


class TestRasterAndVectorSources:
    def _engine(self, tmp_path: Path, synthetic_provider, **kw) -> IndicatorEngine:
        raster = RasterNDVIProvider(write_catalog(tmp_path / "ndvi", **kw))
        assert raster.load(), raster.error
        return IndicatorEngine(synthetic=synthetic_provider, raster=raster)

    def test_raster_ndvi_used_and_labelled(self, tmp_path: Path, synthetic_provider) -> None:
        eng = self._engine(tmp_path, synthetic_provider)
        pid = clean_parcel(synthetic_provider)
        req = supplied_request(synthetic_provider, pid, boundary_wkt=parcel_wkt_wgs84(), ndvi_seasons=None)
        res = eng.calculate(req, store=False)
        veg = res["indicators"]["vegetation"]
        assert veg["status"] == "ok" and veg["provenance"]["source_id"] == "ndvi_raster_catalog:test-fixture-ndvi"
        assert veg["provenance"]["is_synthetic"] is True and veg["provenance"]["method"] == "calculated"
        assert veg["values"]["ndvi_mean_5s"] == pytest.approx(np.mean([0.20 + 0.02 * i + 0.195 for i in range(5)]),
                                                              abs=1e-4)
        assert len(veg["details"]["raster_acquisitions"][HISTORY_SEASONS[0]]) == 3
        assert res["model_input"]["status"] == "ready"

    def test_real_declared_catalog_label(self, tmp_path: Path, synthetic_provider) -> None:
        # Labelling test only: a fixture catalog that declares itself non-synthetic.
        eng = self._engine(tmp_path, synthetic_provider, is_synthetic=False)
        req = supplied_request(synthetic_provider, clean_parcel(synthetic_provider), boundary_wkt=parcel_wkt_wgs84(),
                               ndvi_seasons=None)
        prov = eng.calculate(req, store=False)["indicators"]["vegetation"]["provenance"]
        assert prov["source_type"] == "real_declared" and prov["is_synthetic"] is False
        assert any("not independently verified" in n for n in prov["notes"])

    def test_missing_raster_coverage_never_falls_back_to_synthetic(self, tmp_path: Path, synthetic_provider) -> None:
        eng = self._engine(tmp_path, synthetic_provider)
        pid = next(iter(synthetic_provider._parcels))  # synthetic parcel located far from the fixture raster
        res = eng.calculate(IndicatorRequest(parcel_id=pid), store=False)
        veg = res["indicators"]["vegetation"]
        assert veg["status"] == "insufficient_data"
        assert veg["provenance"]["source_id"] == "ndvi_raster_catalog:test-fixture-ndvi"  # not the synthetic records
        assert synthetic_provider.has_parcel(pid)  # synthetic NDVI existed but was not substituted
        assert "ndvi_mean_5s" not in veg["values"] and not veg["provenance"]["coverage_sufficient"]
        assert res["model_input"]["status"] == "unavailable" and "ndvi_mean_5s" in res["model_input"]["missing_features"]
        reasons = [a["reason"] for v in veg["details"]["raster_acquisitions"].values() for a in v]
        assert all("outside raster extent" in r for r in reasons)

    def test_insufficient_acquisitions(self, tmp_path: Path, synthetic_provider) -> None:
        eng = self._engine(tmp_path, synthetic_provider, n_acq=2)
        req = supplied_request(synthetic_provider, clean_parcel(synthetic_provider), boundary_wkt=parcel_wkt_wgs84(),
                               ndvi_seasons=None)
        veg = eng.calculate(req, store=False)["indicators"]["vegetation"]
        assert veg["status"] == "insufficient_data"
        assert all(s["status"] == "insufficient_data" for s in veg["provenance"]["coverage"]["seasons"].values())

    def test_vector_layers(self, tmp_path: Path, synthetic_provider) -> None:
        from app.indicators.geometry import analyse_geometry

        c = analyse_geometry(parcel_wkt_wgs84())
        lon, lat = c.centroid_lon, c.centroid_lat
        meta = {"name": "fixture-layers", "is_synthetic": True, "source_description": "test fixture"}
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
        eng = IndicatorEngine(synthetic=synthetic_provider, vector=vec)
        req = supplied_request(synthetic_provider, clean_parcel(synthetic_provider), boundary_wkt=parcel_wkt_wgs84(),
                               market=None)
        mk = eng.calculate(req, store=False)["indicators"]["market_access"]
        assert mk["status"] == "ok" and mk["provenance"]["source_id"] == "vector_access:fixture-layers+fixture-layers"
        assert mk["values"]["distance_to_market_km"] == pytest.approx(9.98, abs=0.05)
        assert mk["values"]["distance_to_paved_road_km"] == pytest.approx(1.91, abs=0.05)
        assert any("straight-line" in m for m in mk["messages"])

    def test_layer_without_declaration_rejected(self, tmp_path: Path) -> None:
        (tmp_path / "m.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": []}), encoding="utf-8")
        vec = VectorAccessProvider(tmp_path / "m.geojson", None)
        assert not vec.load() and "is_synthetic" in vec.error

    def test_catalog_without_declaration_rejected(self, tmp_path: Path) -> None:
        root = write_catalog(tmp_path / "ndvi")
        cat = json.loads((root / "catalog.json").read_text(encoding="utf-8"))
        del cat["is_synthetic"]
        (root / "catalog.json").write_text(json.dumps(cat), encoding="utf-8")
        prov = RasterNDVIProvider(root)
        assert not prov.load() and "is_synthetic" in prov.error

    def test_catalog_outcome_season_rejected(self, tmp_path: Path) -> None:
        root = write_catalog(tmp_path / "ndvi")
        cat = json.loads((root / "catalog.json").read_text(encoding="utf-8"))
        cat["acquisitions"][0]["season_id"] = OUTCOME_SEASON
        (root / "catalog.json").write_text(json.dumps(cat), encoding="utf-8")
        assert not RasterNDVIProvider(root).load()


class TestRequestHandling:
    def test_unknown_parcel_without_geometry(self, indicator_engine) -> None:
        with pytest.raises(GeometryValidationError):
            indicator_engine.calculate(IndicatorRequest(parcel_id="UNKNOWN-1"))

    def test_unknown_parcel_with_geometry_only(self, indicator_engine) -> None:
        res = indicator_engine.calculate(IndicatorRequest(parcel_id="UNKNOWN-2", boundary_wkt=parcel_wkt_wgs84()),
                                         store=False)
        assert res["geometry"]["valid"]
        assert all(g["status"] == "unavailable" for g in res["indicators"].values())
        assert res["model_input"]["status"] == "unavailable"

    def test_outcome_season_rejected(self, indicator_engine, synthetic_provider) -> None:
        pid = clean_parcel(synthetic_provider)
        weather = synthetic_provider.weather_seasons(pid)
        weather[-1] = WeatherSeason(OUTCOME_SEASON, 100, 100, None, 30, 0.1, 5, 0.3)
        with pytest.raises(IndicatorInputError, match="outcome"):
            indicator_engine.calculate(supplied_request(synthetic_provider, pid, weather_seasons=weather))

    def test_inconsistent_irrigation_rejected(self, indicator_engine, synthetic_provider) -> None:
        pid = clean_parcel(synthetic_provider)
        bad = IrrigationRecord(True, "NONE", 0.0, 0.0, 0.5)
        with pytest.raises(IndicatorInputError):
            indicator_engine.calculate(supplied_request(synthetic_provider, pid, irrigation=bad))

    def test_forced_source_not_available(self, indicator_engine) -> None:
        with pytest.raises(IndicatorInputError, match="not configured"):
            indicator_engine.calculate(IndicatorRequest(parcel_id="X-1", boundary_wkt=parcel_wkt_wgs84(),
                                                        sources={"ndvi": "raster"}))
        with pytest.raises(IndicatorInputError, match="not in the synthetic dataset"):
            indicator_engine.calculate(IndicatorRequest(parcel_id="X-1", boundary_wkt=parcel_wkt_wgs84(),
                                                        sources={"weather": "synthetic"}))

    def test_store_and_get(self, synthetic_provider) -> None:
        eng = IndicatorEngine(synthetic=synthetic_provider, store=IndicatorStore(2))
        pids = list(synthetic_provider._parcels)[:3]
        for p in pids:
            eng.calculate(IndicatorRequest(parcel_id=p))
        assert len(eng.store) == 2 and eng.store.get(pids[0]) is None  # LRU eviction
        assert eng.get(pids[2])[1] == "stored_result"
        assert eng.get(pids[0])[1] == "calculated_from_provider_record"
        eng.calculate(IndicatorRequest(parcel_id="CUSTOM-1", boundary_wkt=parcel_wkt_wgs84()))
        assert eng.get("CUSTOM-1")[1] == "stored_result"
        with pytest.raises(ParcelNotFoundError):
            eng.get("NEVER-SEEN")

    def test_synthetic_provider_integrity(self, small_dataset_dir: Path, tmp_path: Path) -> None:
        import shutil

        dst = tmp_path / "ds"
        shutil.copytree(small_dataset_dir, dst)
        df = pd.read_parquet(dst / "raw" / "irrigation.parquet")
        df.loc[0, "irrigation_reliability"] = 0.123
        df.to_parquet(dst / "raw" / "irrigation.parquet", index=False)
        p = SyntheticPhase2Provider(dst)
        assert not p.load() and "SHA-256" in p.error
        m = json.loads((small_dataset_dir / "manifest.json").read_text(encoding="utf-8"))
        m["synthetic"] = False
        shutil.copytree(small_dataset_dir, tmp_path / "ds2")
        (tmp_path / "ds2" / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
        p2 = SyntheticPhase2Provider(tmp_path / "ds2")
        assert not p2.load() and "synthetic: true" in p2.error

    def test_provider_never_exposes_outcomes(self, synthetic_provider) -> None:
        pid = next(iter(synthetic_provider._parcels))
        loan = synthetic_provider.loan_terms(pid).__dict__
        assert not {"max_days_past_due", "restructured_flag", "target_high_risk"} & set(loan)
        assert all("target_high_risk" not in r for r in synthetic_provider._loans.values())
