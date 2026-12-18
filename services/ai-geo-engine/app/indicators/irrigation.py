"""Irrigation indicators: validation of irrigation records and water availability.

The parcel-level ``water_availability_index`` is the mean of the five seasonal values (Phase 2).
Seasonal values are used when recorded/supplied; otherwise they can be calculated from irrigation
reliability, irrigated fraction, irrigation type and seasonal rainfall ratio with the Phase 2
formula (:func:`seasonal_water_availability`). The drought-erosion parameters per irrigation type
are Phase 2 modelling assumptions, not calibrated field measurements.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from app.datasets.synthetic import reference as ref
from app.indicators.seasons import HISTORY_SEASONS, SEASON_TYPE

IRRIGATION_FEATURES = ("irrigation_available", "irrigation_type", "irrigation_reliability",
                       "irrigated_area_fraction", "water_availability_index")


@dataclass
class IrrigationRecord:
    irrigation_available: bool | None
    irrigation_type: str | None
    irrigation_reliability: float | None
    irrigated_area_fraction: float | None
    water_availability_index: float | None = None
    seasonal_water_availability: dict[str, float] | None = None


@dataclass
class IrrigationResult:
    status: str
    values: dict[str, Any]
    messages: list[str] = field(default_factory=list)
    calculated_items: list[str] = field(default_factory=list)
    seasons: list[dict[str, Any]] = field(default_factory=list)


def validate_irrigation(rec: IrrigationRecord) -> list[str]:
    """Problems with a record: missing fields, out-of-range values or contradictions."""
    errs = []
    for f in ("irrigation_available", "irrigation_type", "irrigation_reliability", "irrigated_area_fraction"):
        if getattr(rec, f) is None:
            errs.append(f"{f} is missing")
    if errs:
        return errs
    if rec.irrigation_type not in ref.ALL_IRRIGATION_TYPES:
        errs.append(f"irrigation_type {rec.irrigation_type!r} not in {list(ref.ALL_IRRIGATION_TYPES)}")
    for f in ("irrigation_reliability", "irrigated_area_fraction", "water_availability_index"):
        v = getattr(rec, f)
        if v is not None and not 0 <= v <= 1:
            errs.append(f"{f} must be within [0, 1] (got {v})")
    if rec.irrigation_available != (rec.irrigation_type != ref.IRRIGATION_NONE):
        errs.append("irrigation_available must be false exactly when irrigation_type is NONE")
    if not rec.irrigation_available and (rec.irrigation_reliability or rec.irrigated_area_fraction):
        errs.append("irrigation_reliability and irrigated_area_fraction must be 0 without irrigation")
    for s, v in (rec.seasonal_water_availability or {}).items():
        if s not in HISTORY_SEASONS:
            errs.append(f"seasonal water availability for unknown/non-history season {s!r}")
        elif not 0 <= v <= 1:
            errs.append(f"seasonal water availability for {s} must be within [0, 1]")
    return errs


def seasonal_water_availability(reliability: float, fraction: float, irrigation_type: str,
                                rain_ratio: dict[str, float]) -> dict[str, float]:
    """Seasonal water availability (Phase 2 definition) from irrigation and rainfall/normal ratios.

    ``buffer = reliability x fraction`` eroded by the effective rainfall deficit (Rabi carries 60 % of
    the preceding Kharif deficit), topped up by rainfall adequacy (Rabi rainfall weighted 0.5).
    """
    missing = [s for s in HISTORY_SEASONS if s not in rain_ratio]
    if missing:
        raise ValueError(f"rainfall ratio missing for seasons {missing}")
    erosion = ref.IRRIGATION_DROUGHT_EROSION.get(irrigation_type, 0.0)
    buffer = round(reliability, 4) * round(fraction, 4)
    out, prev_deficit = {}, None
    for s in HISTORY_SEASONS:
        ratio = rain_ratio[s]
        deficit = min(1.0, max(0.0, 1.0 - ratio))
        kharif = SEASON_TYPE[s] == ref.KHARIF
        eff = deficit if kharif or prev_deficit is None else 0.4 * deficit + 0.6 * prev_deficit
        buffer_eff = buffer * (1 - erosion * eff)
        adequacy = min(max(ratio, 0.0), 1.2) / 1.2 * (1.0 if kharif else 0.5)
        out[s] = round(float(np.clip(buffer_eff + (1 - buffer_eff) * adequacy, 0, 1)), 4)
        prev_deficit = deficit
    return out


def irrigation_indicators(rec: IrrigationRecord) -> IrrigationResult:
    errs = validate_irrigation(rec)
    if errs:
        return IrrigationResult("invalid", {}, errs)
    values: dict[str, Any] = {
        "irrigation_available": bool(rec.irrigation_available),
        "irrigation_type": rec.irrigation_type,
        "irrigation_reliability": round(float(rec.irrigation_reliability), 4),
        "irrigated_area_fraction": round(float(rec.irrigated_area_fraction), 4),
    }
    calculated, msgs, seasons = [], [], []
    seasonal = rec.seasonal_water_availability or {}
    if seasonal:
        seasons = [{"season_id": s, "water_availability_index": seasonal.get(s)} for s in HISTORY_SEASONS]
    if all(s in seasonal for s in HISTORY_SEASONS):
        mean = round(float(np.mean([seasonal[s] for s in HISTORY_SEASONS])), 4)
        if rec.water_availability_index is not None and abs(mean - rec.water_availability_index) > 1e-3:
            msgs.append(f"Supplied water_availability_index {rec.water_availability_index} differs from the mean "
                        f"of seasonal values ({mean}); seasonal mean used")
        values["water_availability_index"] = mean
        calculated.append("water_availability_index (mean of seasonal values)")
    elif rec.water_availability_index is not None:
        values["water_availability_index"] = round(float(rec.water_availability_index), 4)
    else:
        msgs.append("water_availability_index unavailable: neither a parcel value nor all five seasonal values "
                    "were provided")
    ok = all(f in values for f in IRRIGATION_FEATURES)
    return IrrigationResult("ok" if ok else "insufficient_data", values, msgs, calculated, seasons)
