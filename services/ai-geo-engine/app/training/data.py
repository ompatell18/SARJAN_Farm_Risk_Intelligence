"""Loading the Phase 2 synthetic dataset for training, with integrity checks."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from app.scoring.feature_contract import ID_COLUMN, MODEL_FEATURES, TARGET


class DatasetIntegrityError(RuntimeError):
    pass


@dataclass
class TrainingData:
    dataset_dir: Path
    frame: pd.DataFrame  # parcel_id, MODEL_FEATURES..., target, district_code, state, farm_area_ha
    manifest: dict
    manifest_sha256: str
    features_file_sha256: str

    @property
    def X(self) -> pd.DataFrame:
        return self.frame[MODEL_FEATURES]

    @property
    def y(self) -> pd.Series:
        return self.frame[TARGET]

    def reference(self) -> dict:
        cfg = self.manifest.get("config", {})
        return {
            "dataset_name": self.manifest.get("dataset_name"),
            "dataset_dir": self.dataset_dir.as_posix(),
            "manifest_sha256": self.manifest_sha256,
            "model_features_parquet_sha256": self.features_file_sha256,
            "model_features_content_hash": self.manifest.get("content_hashes", {}).get("model_features"),
            "generator_seed": cfg.get("seed"),
            "n_parcels": int(len(self.frame)),
            "target_prevalence": round(float(self.y.mean()), 4),
            "regenerate_command": self.manifest.get("regenerate_command"),
            "synthetic": bool(self.manifest.get("synthetic", False)),
        }


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_training_data(dataset_dir: Path | str) -> TrainingData:
    root = Path(dataset_dir)
    manifest_path = root / "manifest.json"
    features_path = root / "processed" / "model_features.parquet"
    parcels_path = root / "raw" / "parcels.parquet"
    for p in (manifest_path, features_path, parcels_path):
        if not p.exists():
            raise DatasetIntegrityError(f"Missing dataset file: {p}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("synthetic") is not True:
        raise DatasetIntegrityError("Training is restricted to datasets flagged synthetic in their manifest")
    file_sha = _sha256(features_path)
    expected = manifest.get("files", {}).get("processed/model_features.parquet", {}).get("sha256")
    if expected and expected != file_sha:
        raise DatasetIntegrityError("processed/model_features.parquet does not match its manifest SHA-256")

    features = pd.read_parquet(features_path)
    missing = [c for c in (ID_COLUMN, TARGET, *MODEL_FEATURES) if c not in features.columns]
    if missing:
        raise DatasetIntegrityError(f"Feature table lacks contract columns: {missing}")
    parcels = pd.read_parquet(parcels_path, columns=["parcel_id", "district_code", "state", "farm_area_ha"])
    frame = features[[ID_COLUMN, *MODEL_FEATURES, TARGET]].merge(parcels, on=ID_COLUMN, validate="1:1")
    if len(frame) != len(features) or frame[MODEL_FEATURES].isna().any().any():
        raise DatasetIntegrityError("Feature table could not be joined cleanly to parcels or contains NaN")
    return TrainingData(root, frame, manifest, _sha256(manifest_path), file_sha)
