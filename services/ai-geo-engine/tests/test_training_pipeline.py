"""Phase 3 – training pipeline, district split, leakage prevention, artifacts and fairness."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.scoring.artifacts import (
    LATEST_POINTER,
    ModelArtifactIncompatibleError,
    ModelArtifactNotFoundError,
    load_artifact,
    resolve_version,
)
from app.scoring.feature_contract import (
    EXCLUDED_FEATURES,
    FORBIDDEN_COLUMNS,
    MODEL_FEATURES,
    REGIONAL_FEATURES,
    decode_rows,
    encode_records,
)
from app.training.data import DatasetIntegrityError, load_training_data
from app.training.evaluation import best_f1_threshold, calibration_summary, classification_metrics
from app.training.fairness import LANDHOLDING_BANDS, fairness_assessment, landholding_band
from app.training.pipeline import ALGORITHMS, run_leakage_checks
from app.training.split import district_split

METRIC_KEYS = ("roc_auc", "pr_auc", "accuracy", "precision", "recall", "f1", "confusion_matrix", "calibration", "n")


class TestDistrictSplit:
    DISTRICTS = [f"D{i:02d}" for i in range(21)]

    def test_reproducible(self) -> None:
        assert district_split(self.DISTRICTS, 2026) == district_split(list(reversed(self.DISTRICTS)), 2026)

    def test_disjoint_and_complete(self) -> None:
        s = district_split(self.DISTRICTS, 2026, n_test=4, n_validation=4)
        tr, va, te = set(s.train), set(s.validation), set(s.test)
        assert not (tr & va or tr & te or va & te)
        assert tr | va | te == set(self.DISTRICTS)
        assert (len(tr), len(va), len(te)) == (13, 4, 4)

    def test_seed_changes_assignment(self) -> None:
        assert district_split(self.DISTRICTS, 1).test != district_split(self.DISTRICTS, 2).test

    def test_too_few_districts_rejected(self) -> None:
        with pytest.raises(ValueError):
            district_split(["A", "B", "C"], 1)

    def test_trained_split_has_no_district_overlap(self, trained) -> None:
        result, _ = trained
        sp = result.metadata["split"]
        assert not set(sp["train"]) & set(sp["test"])
        assert not set(sp["validation"]) & set(sp["test"])
        assert not set(sp["train"]) & set(sp["validation"])
        assert set(result.test_frame["district_code"]) <= set(sp["test"])
        summary = sp["summary"]
        assert sum(summary[k]["parcels"] for k in ("train", "validation", "test")) == 1500
        for k in ("train", "validation", "test"):
            assert 0 < summary[k]["prevalence"] < 1


class TestLeakagePrevention:
    def test_contract_excludes_identifiers_and_outcomes(self) -> None:
        feats = set(MODEL_FEATURES)
        assert not feats & FORBIDDEN_COLUMNS
        assert not feats & set(EXCLUDED_FEATURES)
        for col in ("parcel_id", "district_code", "village", "latitude", "max_days_past_due", "restructured_flag",
                    "farm_area_ha", "loan_amount_inr", "annual_rainfall_normal_mm"):
            assert col not in feats

    def test_all_pipeline_leakage_checks_passed(self, trained) -> None:
        result, _ = trained
        checks = result.metadata["leakage_checks"]
        assert checks and all(c["passed"] for c in checks), [c for c in checks if not c["passed"]]

    def test_district_constant_proxy_is_detected(self, small_dataset_dir: Path) -> None:
        data = load_training_data(small_dataset_dir)
        # Turn a parcel-level feature into a district constant (an identifier proxy).
        data.frame["tmax_mean_c"] = data.frame.groupby("district_code")["tmax_mean_c"].transform("mean")
        split = district_split(data.frame["district_code"], 2026)
        checks = run_leakage_checks(data, split, split.assign(data.frame["district_code"]), 0.8)
        proxy = next(c for c in checks if c["name"] == "no_undeclared_district_constant_features")
        assert not proxy["passed"] and "tmax_mean_c" in proxy["detail"]

    def test_regional_drought_features_are_declared(self, trained) -> None:
        result, _ = trained
        assert set(result.metadata["regional_features"]) == REGIONAL_FEATURES

    def test_every_feature_has_prediction_point_availability(self, trained) -> None:
        result, _ = trained
        avail = result.metadata["feature_availability"]
        assert list(avail) == MODEL_FEATURES
        assert all("before sanction" in v or "known at sanction" in v for v in avail.values())

    def test_encode_decode_roundtrip(self, small_dataset_dir: Path) -> None:
        mf = pd.read_parquet(small_dataset_dir / "processed" / "model_features.parquet").head(50)
        again = encode_records(decode_rows(mf))
        np.testing.assert_allclose(again.to_numpy(), mf[MODEL_FEATURES].to_numpy(dtype=float))


class TestTrainingAndMetrics:
    def test_both_models_trained_and_compared(self, trained) -> None:
        result, _ = trained
        comp = result.metadata["metrics"]["comparison"]
        assert set(comp) == set(ALGORITHMS)
        for algo in ALGORITHMS:
            for split in ("cv_out_of_fold_train", "validation", "test"):
                m = comp[algo]["metrics"][split]
                for key in METRIC_KEYS:
                    assert key in m
                assert 0 <= m["roc_auc"] <= 1
                assert set(m["confusion_matrix"]) == {"tn", "fp", "fn", "tp"}
                assert sum(m["confusion_matrix"].values()) == m["n"]

    def test_selection_uses_validation_only(self, trained) -> None:
        result, _ = trained
        sel = result.metadata["model_selection"]
        best = max(ALGORITHMS, key=lambda a: (sel["validation_roc_auc"][a], sel["validation_pr_auc"][a]))
        assert sel["selected"] == best == result.algorithm
        assert "Test districts are not consulted" in sel["rule"]

    def test_threshold_from_training_oof(self, trained) -> None:
        result, _ = trained
        md = result.metadata
        assert "out-of-fold" in md["classification_threshold_method"]
        assert md["classification_threshold"] == md["metrics"]["comparison"][md["algorithm"]]["threshold"]

    def test_generator_reference_reported(self, trained) -> None:
        ref = trained[0].metadata["metrics"]["generator_reference_auc"]
        assert ref["available"] and 0.5 < ref["test"]["observable_score_auc"] < 1

    def test_classification_metrics_toy(self) -> None:
        y = np.array([0, 0, 1, 1])
        p = np.array([0.1, 0.6, 0.4, 0.9])
        m = classification_metrics(y, p, 0.5)
        assert m["confusion_matrix"] == {"tn": 1, "fp": 1, "fn": 1, "tp": 1}
        assert m["roc_auc"] == 0.75 and m["accuracy"] == 0.5

    def test_calibration_slope_near_one_when_calibrated(self) -> None:
        rng = np.random.default_rng(0)
        p = rng.uniform(0.02, 0.6, 20_000)
        y = (rng.random(20_000) < p).astype(int)
        cal = calibration_summary(y, p)
        assert abs(cal["calibration_slope"] - 1) < 0.1 and cal["expected_calibration_error"] < 0.02

    def test_best_f1_threshold_in_grid(self) -> None:
        rng = np.random.default_rng(1)
        y = rng.integers(0, 2, 500)
        t = best_f1_threshold(y, np.clip(y * 0.5 + rng.random(500) * 0.5, 0, 1))
        assert 0.05 <= t <= 0.8


class TestArtifacts:
    def test_artifact_files_and_metadata(self, trained, small_dataset_dir: Path) -> None:
        result, out = trained
        d = result.artifact_dir
        for name in ("metadata.json", "feature_columns.json", "training_config.json", "metrics.json",
                     "evaluation/evaluation_report.md", "evaluation/fairness_report.md",
                     "evaluation/fairness_report.json"):
            assert (d / name).exists(), name
        assert (d / ("model.json" if result.algorithm == "xgboost" else "model.txt")).exists()
        md = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
        manifest = json.loads((small_dataset_dir / "manifest.json").read_text(encoding="utf-8"))
        assert md["dataset"]["model_features_parquet_sha256"] == \
            manifest["files"]["processed/model_features.parquet"]["sha256"]
        for key in ("model_version", "trained_at_utc", "feature_names", "training_config", "metrics",
                    "hyperparameters", "synthetic_data_warning", "prediction_point"):
            assert md[key]
        assert md["feature_names"] == MODEL_FEATURES
        assert resolve_version(out, None) == result.model_version
        assert "SYNTHETIC" in md["synthetic_data_warning"]

    def test_load_and_predict_matches_training(self, trained) -> None:
        result, out = trained
        loaded = load_artifact(out)
        X = result.test_frame[MODEL_FEATURES]
        np.testing.assert_allclose(loaded.model.predict_proba(X), result.test_frame["predicted_probability"],
                                   atol=1e-6)

    def _copy(self, trained, tmp_path: Path) -> tuple[Path, str]:
        result, out = trained
        dst = tmp_path / "models"
        shutil.copytree(out, dst)
        return dst, result.model_version

    def test_missing_artifact_dir(self, tmp_path: Path) -> None:
        with pytest.raises(ModelArtifactNotFoundError):
            load_artifact(tmp_path / "nothing-here")

    def test_feature_mismatch_is_incompatible(self, trained, tmp_path: Path) -> None:
        root, version = self._copy(trained, tmp_path)
        meta_path = root / version / "metadata.json"
        md = json.loads(meta_path.read_text(encoding="utf-8"))
        md["feature_names"] = list(reversed(md["feature_names"]))
        meta_path.write_text(json.dumps(md), encoding="utf-8")
        with pytest.raises(ModelArtifactIncompatibleError):
            load_artifact(root)

    def test_self_test_mismatch_is_incompatible(self, trained, tmp_path: Path) -> None:
        root, version = self._copy(trained, tmp_path)
        meta_path = root / version / "metadata.json"
        md = json.loads(meta_path.read_text(encoding="utf-8"))
        md["self_test"]["probability"] = min(1.0, md["self_test"]["probability"] + 0.2)
        meta_path.write_text(json.dumps(md), encoding="utf-8")
        with pytest.raises(ModelArtifactIncompatibleError, match="Self-test"):
            load_artifact(root)

    def test_corrupt_model_file_is_incompatible(self, trained, tmp_path: Path) -> None:
        root, version = self._copy(trained, tmp_path)
        for f in (root / version).glob("model.*"):
            f.write_text("not a model", encoding="utf-8")
        with pytest.raises(ModelArtifactIncompatibleError):
            load_artifact(root)

    def test_path_traversal_version_rejected(self, trained, tmp_path: Path) -> None:
        root, _ = self._copy(trained, tmp_path)
        (root / LATEST_POINTER).write_text("../../etc", encoding="utf-8")
        with pytest.raises(ModelArtifactIncompatibleError):
            load_artifact(root)

    def test_tampered_dataset_rejected(self, small_dataset_dir: Path, tmp_path: Path) -> None:
        dst = tmp_path / "ds"
        shutil.copytree(small_dataset_dir, dst)
        df = pd.read_parquet(dst / "processed" / "model_features.parquet")
        df.loc[0, "target_high_risk"] = 1 - df.loc[0, "target_high_risk"]
        df.to_parquet(dst / "processed" / "model_features.parquet", index=False)
        with pytest.raises(DatasetIntegrityError):
            load_training_data(dst)


class TestFairness:
    def test_band_edges(self) -> None:
        bands = landholding_band(pd.Series([0.2, 0.999, 1.0, 1.99, 2.0, 4.0, 9.99, 10.0, 25.0]))
        labels = [b[0] for b in LANDHOLDING_BANDS]
        assert list(bands) == [labels[0], labels[0], labels[1], labels[1], labels[2], labels[3], labels[3],
                               labels[4], labels[4]]

    def test_report_structure(self, trained) -> None:
        result, _ = trained
        rep = json.loads((result.artifact_dir / "evaluation" / "fairness_report.json").read_text(encoding="utf-8"))
        assert set(rep["groups"]) == {b[0] for b in LANDHOLDING_BANDS}
        assert sum(g["parcels"] for g in rep["groups"].values()) == rep["overall"]["parcels"]
        for g in rep["groups"].values():
            for key in ("prevalence", "precision", "recall", "false_positive_rate", "false_negative_rate",
                        "selection_rate", "sufficient_sample"):
                assert key in g
        assert any("not as a protected attribute" in x for x in rep["limitations"])

    def test_small_groups_flagged_insufficient(self, trained) -> None:
        result, _ = trained
        frame = result.test_frame.copy()
        frame["farm_area_ha"] = 0.5
        frame.iloc[:5, frame.columns.get_loc("farm_area_ha")] = 12.0  # tiny "Large" group
        rep = fairness_assessment(frame, result.metadata)
        large = rep["groups"]["Large (>=10 ha)"]
        assert large["parcels"] == 5 and not large["sufficient_sample"] and large["roc_auc"] is None
        assert large["notes"]
