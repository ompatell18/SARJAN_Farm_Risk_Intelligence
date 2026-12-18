"""Reproducible district-level train / validation / test split."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class DistrictSplit:
    seed: int
    train: tuple[str, ...]
    validation: tuple[str, ...]
    test: tuple[str, ...]

    def assign(self, districts: pd.Series) -> pd.Series:
        mapping = {**{d: "train" for d in self.train}, **{d: "validation" for d in self.validation},
                   **{d: "test" for d in self.test}}
        out = districts.map(mapping)
        if out.isna().any():
            raise ValueError(f"Districts without a split: {sorted(districts[out.isna()].unique())}")
        return out

    def to_dict(self) -> dict:
        return {"seed": self.seed, "train": list(self.train), "validation": list(self.validation),
                "test": list(self.test)}


def district_split(districts: list[str] | pd.Series, seed: int, n_test: int = 4, n_validation: int = 4) -> DistrictSplit:
    """Shuffle the sorted unique districts with a fixed seed and cut them into test / validation / train.

    The assignment depends only on the set of district codes and the seed — never on outcomes
    or model performance.
    """
    unique = sorted(set(districts))
    if len(unique) < n_test + n_validation + 2:
        raise ValueError(f"Need at least {n_test + n_validation + 2} districts, got {len(unique)}")
    order = list(np.random.default_rng(seed).permutation(unique))
    test = tuple(sorted(order[:n_test]))
    validation = tuple(sorted(order[n_test:n_test + n_validation]))
    train = tuple(sorted(order[n_test + n_validation:]))
    return DistrictSplit(seed, train, validation, test)
