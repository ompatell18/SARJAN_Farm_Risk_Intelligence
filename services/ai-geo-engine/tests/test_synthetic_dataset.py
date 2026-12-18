"""Phase 2 - synthetic agricultural dataset generation, validation and storage tests."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.datasets.synthetic import SyntheticDataset, SyntheticDatasetConfig, generate_dataset
from app.datasets.synthetic import reference as ref
from app.datasets.synthetic.__main__ import main as cli_main
from app.datasets.synthetic.dictionary import build_data_dictionary
from app.datasets.synthetic.storage import write_dataset
from app.datasets.synthetic.validation import LEAKAGE_COLUMNS, table_hash, univariate_aucs, validate_dataset

N = 800
SEED = 11


@pytest.fixture(scope="module")
def ds() -> SyntheticDataset:
    return generate_dataset(SyntheticDatasetConfig(n_parcels=N, seed=SEED))


class TestValidationSuite:
    def test_all_validation_checks_pass(self, ds: SyntheticDataset) -> None:
        results = validate_dataset(ds, check_reproducibility=True)
        failed = [f"{r.name}: {r.detail}" for r in results if not r.passed]
        assert not failed, failed
        categories = {r.category for r in results}
        for required in ("uniqueness", "duplicates", "geography", "ndvi", "weather", "irrigation",
                         "completeness", "missing", "target", "leakage", "reproducibility"):
            assert required in categories


class TestUniquenessAndDuplicates:
    def test_parcel_ids_unique(self, ds: SyntheticDataset) -> None:
        assert ds.raw["parcels"]["parcel_id"].is_unique
        assert len(ds.raw["parcels"]) == N

    def test_parcel_id_format(self, ds: SyntheticDataset) -> None:
        assert ds.raw["parcels"]["parcel_id"].str.fullmatch(r"SYN-[A-Z]{2}-[A-Z]{3}-\d{6}").all()

    def test_no_duplicate_records(self, ds: SyntheticDataset) -> None:
        assert not ds.raw["parcels"].drop(columns="parcel_id").duplicated().any()
        for name in ("crop_history", "seasonal_ndvi", "weather_seasonal"):
            assert not ds.raw[name].duplicated(["parcel_id", "season_index"]).any()


class TestGeography:
    def test_coordinates_in_india(self, ds: SyntheticDataset) -> None:
        p = ds.raw["parcels"]
        assert p["latitude"].between(*ref.INDIA_LAT_RANGE).all()
        assert p["longitude"].between(*ref.INDIA_LON_RANGE).all()

    def test_boundary_wkt_is_closed_polygon(self, ds: SyntheticDataset) -> None:
        wkt = ds.raw["parcels"]["boundary_wkt"].iloc[0]
        assert wkt.startswith("POLYGON((") and wkt.endswith("))")
        pts = wkt[9:-2].split(", ")
        assert len(pts) == 5 and pts[0] == pts[-1]
        assert (ds.raw["parcels"]["crs_epsg"] == 4326).all()

    def test_multiple_regions_represented(self, ds: SyntheticDataset) -> None:
        assert ds.raw["parcels"]["state"].nunique() >= 10
        assert ds.raw["parcels"]["district"].nunique() >= 18


class TestIndicators:
    def test_ndvi_ranges(self, ds: SyntheticDataset) -> None:
        nd = ds.raw["seasonal_ndvi"].dropna(subset=["ndvi_mean"])
        for col in ("ndvi_mean", "ndvi_min", "ndvi_max"):
            assert nd[col].between(-1, 1).all()
        assert (nd["ndvi_min"] <= nd["ndvi_mean"]).all() and (nd["ndvi_mean"] <= nd["ndvi_max"]).all()
        assert (ds.raw["seasonal_ndvi"]["source"] == "SYNTHETIC_SATELLITE_PROXY").all()

    def test_rainfall_and_temperature_valid(self, ds: SyntheticDataset) -> None:
        w = ds.raw["weather_seasonal"]
        assert (w["rainfall_mm"].dropna() >= 0).all()
        assert (w["tmin_mean_c"] < w["tmax_mean_c"]).all()
        assert w["tmax_mean_c"].between(15, 48).all()
        assert set(w["drought_severity_class"]) <= set(ref.DROUGHT_CLASSES)

    def test_irrigation_consistency(self, ds: SyntheticDataset) -> None:
        irr = ds.raw["irrigation"]
        none = irr["irrigation_type"] == ref.IRRIGATION_NONE
        assert ((~irr["irrigation_available"]) == none).all()
        assert (irr.loc[none, "irrigation_reliability"] == 0).all()
        assert irr["irrigation_reliability"].between(0, 1).all()

    def test_five_seasons_per_parcel(self, ds: SyntheticDataset) -> None:
        for name in ("crop_history", "seasonal_ndvi", "weather_seasonal"):
            counts = ds.raw[name].groupby("parcel_id")["season_index"].nunique()
            assert len(counts) == N and (counts == 5).all()

    def test_multiple_crop_types(self, ds: SyntheticDataset) -> None:
        crops = set(ds.raw["crop_history"]["crop_type"])
        assert {"WHEAT", "RICE", "COTTON", "GROUNDNUT", "MAIZE"} <= crops

    def test_seasonal_aggregate_relationship(self, ds: SyntheticDataset) -> None:
        agri = ds.interim["agri_indicators"]
        nd = ds.raw["seasonal_ndvi"]
        pid = agri.loc[agri["ndvi_imputed_seasons"] == 0, "parcel_id"].iloc[0]
        expected = nd.loc[nd["parcel_id"] == pid, "ndvi_mean"].mean()
        assert agri.loc[agri["parcel_id"] == pid, "ndvi_mean_5s"].item() == pytest.approx(expected, abs=1e-4)

    def test_irrigation_lowers_drought_vigour_loss(self, ds: SyntheticDataset) -> None:
        """Agronomic sanity: irrigated parcels keep higher crop vigour on average."""
        mf = ds.processed["model_features"]
        g = mf.groupby("irrigation_available")["vigour_mean_5s"].mean()
        assert g.loc[1] > g.loc[0]


class TestMissingValues:
    def test_processed_and_interim_have_no_missing(self, ds: SyntheticDataset) -> None:
        assert ds.processed["model_features"].isna().sum().sum() == 0
        for df in ds.interim.values():
            assert df.isna().sum().sum() == 0

    def test_raw_missing_only_documented(self, ds: SyntheticDataset) -> None:
        ch = ds.raw["crop_history"]
        assert (ch["sowing_date"].isna() == ch["is_fallow"]).all()
        assert ds.raw["parcels"].isna().sum().sum() == 0
        assert ds.raw["credit_outcomes"].isna().sum().sum() == 0

    def test_no_infinite_values(self, ds: SyntheticDataset) -> None:
        num = ds.processed["model_features"].select_dtypes("number").to_numpy(dtype=float)
        assert np.isfinite(num).all()


class TestTarget:
    def test_target_binary_and_prevalence(self, ds: SyntheticDataset) -> None:
        y = ds.processed["model_features"]["target_high_risk"]
        assert set(y.unique()) == {0, 1}
        assert abs(y.mean() - ds.config.target_prevalence) <= 0.05  # n=800 -> 3.3 SE ~ 0.045

    def test_target_matches_definition(self, ds: SyntheticDataset) -> None:
        lo = ds.raw["credit_outcomes"]
        derived = ((lo["max_days_past_due"] >= 90) | lo["restructured_flag"]).astype(int)
        assert (derived == lo["target_high_risk"]).all()

    def test_no_leakage_columns_in_features(self, ds: SyntheticDataset) -> None:
        assert not set(ds.feature_columns) & set(LEAKAGE_COLUMNS)
        for geo in ("state", "district", "village", "latitude", "longitude"):
            assert geo not in ds.feature_columns

    def test_target_not_trivially_separable(self, ds: SyntheticDataset) -> None:
        aucs = univariate_aucs(ds)
        assert max(aucs.values()) < 0.80

    def test_target_has_real_signal(self, ds: SyntheticDataset) -> None:
        from sklearn.metrics import roc_auc_score

        y = ds.processed["model_features"]["target_high_risk"]
        auc = roc_auc_score(y, ds.diagnostics["observable_logit"])
        assert 0.65 < auc < 0.90

    def test_drought_and_irrigation_direction(self, ds: SyntheticDataset) -> None:
        mf = ds.processed["model_features"]
        assert mf.loc[mf["irrigation_available"] == 0, "target_high_risk"].mean() > \
            mf.loc[mf["irrigation_available"] == 1, "target_high_risk"].mean()


class TestReproducibilityAndConfig:
    def test_same_seed_identical(self) -> None:
        cfg = SyntheticDatasetConfig(n_parcels=150, seed=3)
        a, b = generate_dataset(cfg), generate_dataset(cfg)
        for name, (_, df) in a.all_tables().items():
            assert table_hash(df) == table_hash(b.all_tables()[name][1]), name

    def test_different_seed_differs(self) -> None:
        cfg = SyntheticDatasetConfig(n_parcels=150, seed=3)
        a, b = generate_dataset(cfg), generate_dataset(replace(cfg, seed=4))
        assert table_hash(a.raw["parcels"]) != table_hash(b.raw["parcels"])

    @pytest.mark.parametrize("n", [60, 333, 1200])
    def test_configurable_size(self, n: int) -> None:
        d = generate_dataset(SyntheticDatasetConfig(n_parcels=n, seed=5))
        assert len(d.raw["parcels"]) == n
        assert len(d.raw["crop_history"]) == 5 * n
        assert len(d.processed["model_features"]) == n

    @pytest.mark.parametrize("kwargs", [{"n_parcels": 10}, {"target_prevalence": 0.9},
                                        {"formats": ("xlsx",)}, {"n_history_seasons": 4}])
    def test_invalid_config_rejected(self, kwargs: dict) -> None:
        with pytest.raises(ValueError):
            SyntheticDatasetConfig(**kwargs)

    def test_feature_schema_stable_across_seeds(self) -> None:
        a = generate_dataset(SyntheticDatasetConfig(n_parcels=100, seed=1))
        b = generate_dataset(SyntheticDatasetConfig(n_parcels=100, seed=2))
        assert a.feature_columns == b.feature_columns


class TestDocumentationAndStorage:
    def test_every_column_documented(self, ds: SyntheticDataset) -> None:
        dd = build_data_dictionary(ds.all_tables())
        total_cols = sum(len(df.columns) for _, df in ds.all_tables().values())
        assert len(dd) == total_cols
        for col in ("feature_name", "data_type", "unit", "valid_range", "description", "synthetic", "model_training"):
            assert dd[col].astype(str).str.len().gt(0).all()

    def test_write_dataset_layout(self, ds: SyntheticDataset, tmp_path: Path) -> None:
        manifest = write_dataset(ds, tmp_path, check_reproducibility=False)
        root = tmp_path / ds.config.dataset_name
        for layer, names in (("raw", ds.raw), ("interim", ds.interim), ("processed", ds.processed)):
            for name in names:
                assert (root / layer / f"{name}.parquet").exists()
                assert (root / layer / f"{name}.csv").exists()
        for rpt in ("data_dictionary.csv", "data_dictionary.md", "quality_report.json", "quality_report.md"):
            assert (root / "reports" / rpt).exists()
        assert manifest["checks_passed"] == manifest["checks_total"]
        back = pd.read_parquet(root / "processed" / "model_features.parquet")
        assert back.shape == ds.processed["model_features"].shape
        feats = json.loads((root / "processed" / "feature_columns.json").read_text(encoding="utf-8"))
        assert feats["features"] == ds.feature_columns

    def test_cli_end_to_end(self, tmp_path: Path) -> None:
        code = cli_main(["--n-parcels", "120", "--seed", "9", "--name", "cli_test", "--output-dir", str(tmp_path),
                         "--formats", "parquet", "--skip-reproducibility-check"])
        assert code == 0
        root = tmp_path / "cli_test"
        assert (root / "processed" / "model_features.parquet").exists()
        assert not (root / "processed" / "model_features.csv").exists()
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["config"]["n_parcels"] == 120 and manifest["synthetic"] is True
