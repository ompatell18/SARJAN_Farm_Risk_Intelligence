"""Configurable risk bands over the predicted (synthetic) high-risk probability.

These bands are decision-support groupings for credit officers. They are NOT an
approved lending policy and do not approve or reject any loan.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RiskBands:
    medium_min: float = 0.15
    high_min: float = 0.30

    def __post_init__(self) -> None:
        if not 0.0 < self.medium_min < self.high_min < 1.0:
            raise ValueError(f"Risk band thresholds must satisfy 0 < medium ({self.medium_min}) < high "
                             f"({self.high_min}) < 1")

    def band(self, probability: float) -> str:
        if probability >= self.high_min:
            return "High"
        if probability >= self.medium_min:
            return "Medium"
        return "Low"

    def describe(self) -> dict:
        return {
            "Low": f"probability < {self.medium_min:.2f}",
            "Medium": f"{self.medium_min:.2f} <= probability < {self.high_min:.2f}",
            "High": f"probability >= {self.high_min:.2f}",
            "note": "Configurable decision-support thresholds (RISK_BAND_MEDIUM_MIN / RISK_BAND_HIGH_MIN); "
                    "not an approved lending policy.",
        }


def risk_score(probability: float) -> int:
    """Risk score 0-100 = predicted probability x 100, rounded."""
    if not 0.0 <= probability <= 1.0:
        raise ValueError("probability must be within [0, 1]")
    return int(round(probability * 100))
