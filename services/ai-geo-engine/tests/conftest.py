from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture(scope="module")
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


# ── Phase 3 fixtures: a small synthetic dataset and a fast-trained model (deterministic, offline) ──


@pytest.fixture(scope="session")
def small_dataset_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    from app.datasets.synthetic import SyntheticDatasetConfig, generate_dataset
    from app.datasets.synthetic.storage import write_dataset

    root = tmp_path_factory.mktemp("synthetic")
    cfg = SyntheticDatasetConfig(n_parcels=1500, seed=7, dataset_name="p3test", formats=("parquet",))
    write_dataset(generate_dataset(cfg), root, check_reproducibility=False)
    return root / "p3test"


@pytest.fixture(scope="session")
def trained(small_dataset_dir: Path, tmp_path_factory: pytest.TempPathFactory):
    from app.training.pipeline import TrainingConfig, train

    out = tmp_path_factory.mktemp("models")
    cfg = TrainingConfig(dataset_dir=str(small_dataset_dir), output_dir=str(out), fast=True,
                         sensitivity_splits=2, cv_folds=3)
    return train(cfg), out


@pytest.fixture(scope="session")
def risk_service(trained):
    from app.scoring.service import RiskModelService

    _, out = trained
    svc = RiskModelService(out)
    assert svc.load(), svc.error
    return svc


@pytest.fixture(scope="module")
def risk_client(risk_service) -> TestClient:
    from main import create_app

    with TestClient(create_app(risk_service)) as c:
        yield c


@pytest.fixture(scope="session")
def sample_records(small_dataset_dir: Path) -> list[dict]:
    import pandas as pd

    from app.scoring.feature_contract import decode_rows

    mf = pd.read_parquet(small_dataset_dir / "processed" / "model_features.parquet")
    return decode_rows(mf)


# ── Phase 4 fixtures: indicator engine on the small synthetic dataset + local test rasters ──


@pytest.fixture(scope="session")
def synthetic_provider(small_dataset_dir: Path):
    from app.indicators.providers.synthetic import SyntheticPhase2Provider

    p = SyntheticPhase2Provider(small_dataset_dir)
    assert p.load(), p.error
    return p


@pytest.fixture(scope="session")
def indicator_engine(synthetic_provider):
    from app.indicators.engine import IndicatorEngine

    return IndicatorEngine(synthetic=synthetic_provider)


@pytest.fixture(scope="module")
def indicator_client(risk_service, indicator_engine) -> TestClient:
    from main import create_app

    with TestClient(create_app(risk_service, indicator_engine)) as c:
        yield c
