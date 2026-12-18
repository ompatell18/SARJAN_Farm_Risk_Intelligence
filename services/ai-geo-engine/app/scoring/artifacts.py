"""Saving and loading model artifacts (native XGBoost / LightGBM formats, no pickle)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from app.scoring.feature_contract import MODEL_FEATURES

ARTIFACT_SCHEMA_VERSION = "1"
LATEST_POINTER = "LATEST"
METADATA_FILE = "metadata.json"
MODEL_FILES = {"xgboost": "model.json", "lightgbm": "model.txt"}
_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")


class ModelArtifactError(RuntimeError):
    """Base error for unusable model artifacts."""


class ModelArtifactNotFoundError(ModelArtifactError):
    pass


class ModelArtifactIncompatibleError(ModelArtifactError):
    pass


def validate_version(version: str) -> str:
    if not _VERSION_RE.fullmatch(version or ""):
        raise ModelArtifactIncompatibleError(f"Invalid model version string: {version!r}")
    return version


class TreeModel:
    """Thin wrapper over a native booster giving a uniform predict interface."""

    def __init__(self, algorithm: str, booster: Any) -> None:
        if algorithm not in MODEL_FILES:
            raise ModelArtifactIncompatibleError(f"Unsupported algorithm {algorithm!r}")
        self.algorithm = algorithm
        self.booster = booster

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        X = X[MODEL_FEATURES]
        if self.algorithm == "xgboost":
            import xgboost as xgb

            return np.asarray(self.booster.predict(xgb.DMatrix(X, feature_names=MODEL_FEATURES)), dtype=float)
        return np.asarray(self.booster.predict(X), dtype=float)

    def predict_margin(self, X: pd.DataFrame) -> np.ndarray:
        """Raw log-odds output (what TreeSHAP contributions sum to)."""
        X = X[MODEL_FEATURES]
        if self.algorithm == "xgboost":
            import xgboost as xgb

            dm = xgb.DMatrix(X, feature_names=MODEL_FEATURES)
            return np.asarray(self.booster.predict(dm, output_margin=True), dtype=float)
        return np.asarray(self.booster.predict(X, raw_score=True), dtype=float)

    def save(self, directory: Path) -> Path:
        path = directory / MODEL_FILES[self.algorithm]
        self.booster.save_model(str(path))
        return path

    @classmethod
    def load(cls, algorithm: str, directory: Path) -> "TreeModel":
        path = directory / MODEL_FILES.get(algorithm, "?")
        if not path.exists():
            raise ModelArtifactNotFoundError(f"Model file not found: {path}")
        if algorithm == "xgboost":
            import xgboost as xgb

            booster = xgb.Booster()
            booster.load_model(str(path))
        else:
            import lightgbm as lgb

            booster = lgb.Booster(model_file=str(path))
        return cls(algorithm, booster)

    @classmethod
    def from_estimator(cls, algorithm: str, estimator: Any) -> "TreeModel":
        booster = estimator.get_booster() if algorithm == "xgboost" else estimator.booster_
        return cls(algorithm, booster)


@dataclass
class LoadedModel:
    model: TreeModel
    metadata: dict
    directory: Path

    @property
    def version(self) -> str:
        return self.metadata["model_version"]


def save_artifact(root: Path, model: TreeModel, metadata: dict, extra_json: dict[str, Any] | None = None,
                  set_latest: bool = True) -> Path:
    version = validate_version(metadata["model_version"])
    directory = Path(root) / version
    directory.mkdir(parents=True, exist_ok=True)
    model.save(directory)
    (directory / METADATA_FILE).write_text(json.dumps(metadata, indent=2, default=str), encoding="utf-8")
    for name, payload in (extra_json or {}).items():
        target = directory / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(payload if isinstance(payload, str) else json.dumps(payload, indent=2, default=str),
                          encoding="utf-8")
    if set_latest:
        (Path(root) / LATEST_POINTER).write_text(version + "\n", encoding="utf-8")
    return directory


def resolve_version(root: Path, version: str | None) -> str:
    if version:
        return validate_version(version)
    pointer = Path(root) / LATEST_POINTER
    if not pointer.exists():
        raise ModelArtifactNotFoundError(
            f"No trained model found under {Path(root).resolve()} (missing {LATEST_POINTER} pointer). "
            "Run `python -m app.training` to train one.")
    return validate_version(pointer.read_text(encoding="utf-8").strip())


def load_artifact(root: Path | str, version: str | None = None) -> LoadedModel:
    root = Path(root)
    version = resolve_version(root, version)
    directory = root / version
    meta_path = directory / METADATA_FILE
    if not meta_path.exists():
        raise ModelArtifactNotFoundError(f"Model metadata not found: {meta_path}")
    try:
        metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ModelArtifactIncompatibleError(f"Corrupt metadata file {meta_path}: {exc}") from exc
    if metadata.get("artifact_schema_version") != ARTIFACT_SCHEMA_VERSION:
        raise ModelArtifactIncompatibleError(
            f"Artifact schema {metadata.get('artifact_schema_version')!r} != expected {ARTIFACT_SCHEMA_VERSION!r}")
    if metadata.get("feature_names") != MODEL_FEATURES:
        raise ModelArtifactIncompatibleError("Artifact feature names/order differ from the service feature contract")
    if metadata.get("model_version") != version:
        raise ModelArtifactIncompatibleError("Artifact directory name and metadata model_version disagree")
    try:
        model = TreeModel.load(metadata.get("algorithm", "?"), directory)
    except ModelArtifactError:
        raise
    except Exception as exc:  # corrupt/unreadable booster file
        raise ModelArtifactIncompatibleError(f"Could not load model file: {exc}") from exc

    # Self-test: the reloaded model must reproduce the probability recorded at training time.
    st = metadata.get("self_test")
    if not st:
        raise ModelArtifactIncompatibleError("Artifact lacks a self-test record")
    got = model.predict_proba(pd.DataFrame([st["features"]], columns=MODEL_FEATURES))[0]
    if not np.isfinite(got) or abs(got - st["probability"]) > 1e-5:
        raise ModelArtifactIncompatibleError(
            f"Self-test failed: reloaded probability {got:.6f} != recorded {st['probability']:.6f}")
    return LoadedModel(model, metadata, directory)
