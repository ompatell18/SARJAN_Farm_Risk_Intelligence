"""Synthetic agricultural dataset engineering (Phase 2). All data generated here is synthetic."""

from app.datasets.synthetic.config import SyntheticDatasetConfig
from app.datasets.synthetic.generator import SyntheticDataset, generate_dataset

__all__ = ["SyntheticDataset", "SyntheticDatasetConfig", "generate_dataset"]
