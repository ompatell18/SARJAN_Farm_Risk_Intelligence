"""Configuration for the synthetic agricultural dataset generator."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

SUPPORTED_FORMATS: tuple[str, ...] = ("csv", "parquet")


@dataclass(frozen=True)
class SyntheticDatasetConfig:
    """All knobs that influence the generated dataset.

    Two runs with an identical configuration produce byte-identical tables.
    """

    n_parcels: int = 5_000
    seed: int = 42
    # Desired share of target == 1 (higher-risk synthetic outcome).
    target_prevalence: float = 0.18
    # First Kharif season of the five-season history (Kharif YYYY).
    history_start_year: int = 2021
    n_history_seasons: int = 5
    # Number of NDVI acquisitions simulated per crop season (before cloud masking).
    ndvi_obs_per_season: int = 10
    # Minimum cloud-free acquisitions required to report seasonal NDVI statistics.
    min_valid_ndvi_obs: int = 3
    # Share of parcel-season rainfall values blanked to emulate rain-gauge gaps.
    rainfall_gap_rate: float = 0.01
    # Average parcels per synthetic village.
    parcels_per_village: int = 40
    formats: tuple[str, ...] = field(default=SUPPORTED_FORMATS)
    dataset_name: str = "pilot"

    def __post_init__(self) -> None:
        if self.n_parcels < 50:
            raise ValueError("n_parcels must be >= 50 for stable district/target distributions")
        if self.n_parcels > 2_000_000:
            raise ValueError("n_parcels above 2,000,000 is not supported in-memory")
        if not 0.02 <= self.target_prevalence <= 0.5:
            raise ValueError("target_prevalence must be within [0.02, 0.5]")
        if self.n_history_seasons != 5:
            raise ValueError("The Phase 2 schema is defined for exactly five history seasons")
        if not 2000 <= self.history_start_year <= 2100:
            raise ValueError("history_start_year out of range")
        if not 4 <= self.ndvi_obs_per_season <= 40:
            raise ValueError("ndvi_obs_per_season must be within [4, 40]")
        if not 2 <= self.min_valid_ndvi_obs <= self.ndvi_obs_per_season:
            raise ValueError("min_valid_ndvi_obs must be within [2, ndvi_obs_per_season]")
        if not 0.0 <= self.rainfall_gap_rate <= 0.1:
            raise ValueError("rainfall_gap_rate must be within [0, 0.1]")
        if self.parcels_per_village < 5:
            raise ValueError("parcels_per_village must be >= 5")
        unknown = set(self.formats) - set(SUPPORTED_FORMATS)
        if unknown or not self.formats:
            raise ValueError(f"formats must be a non-empty subset of {SUPPORTED_FORMATS}")
        if not self.dataset_name.replace("_", "").replace("-", "").isalnum():
            raise ValueError("dataset_name may contain only letters, digits, '-' and '_'")

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["formats"] = list(self.formats)
        return data
