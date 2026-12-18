"""Rainfall, temperature, heat-stress and drought indicators (Phase 2 definitions).

Season level inputs (one record per history season): rainfall and its normal, seasonal mean
maximum temperature and its anomaly, heat-stress days and the regional drought index. History
level outputs are the model features ``rainfall_dev_*``, ``tmax_*``, ``heat_stress_days_mean`` and
the drought features. Missing values are never imputed here.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from app.datasets.synthetic import reference as ref
from app.indicators.seasons import HISTORY_SEASONS, SEASON_TYPE

#: Heat-stress day thresholds (deg C) – Phase 2 definition.
HEAT_THRESHOLD_C = {ref.KHARIF: 35.0, ref.RABI: 32.0}
#: drought_index cut points for NONE / MILD / MODERATE / SEVERE / EXTREME.
DROUGHT_CUTS = (0.5, 1.0, 1.5, 2.0)
EXPOSURE_LEVEL, SEVERE_LEVEL = 2, 3  # MODERATE+ counts as exposure, SEVERE+ as severe
WEATHER_FEATURES = (
    "rainfall_dev_mean_pct", "rainfall_dev_std_pct", "rainfall_dev_min_pct", "tmax_mean_c", "tmax_anomaly_std_c",
    "heat_stress_days_mean", "drought_index_mean", "drought_index_max", "drought_exposure_seasons",
    "severe_drought_seasons",
)


@dataclass
class WeatherSeason:
    season_id: str
    rainfall_mm: float | None = None
    rainfall_normal_mm: float | None = None
    rainfall_deviation_pct: float | None = None
    tmax_mean_c: float | None = None
    tmax_anomaly_c: float | None = None
    heat_stress_days: float | None = None
    drought_index: float | None = None
    drought_severity_level: int | None = None
    rainfall_imputed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class WeatherResult:
    status: str
    values: dict[str, Any]
    messages: list[str] = field(default_factory=list)
    seasons: list[dict[str, Any]] = field(default_factory=list)
    imputed_items: list[str] = field(default_factory=list)
    calculated_items: list[str] = field(default_factory=list)


def rainfall_deviation_pct(rainfall_mm: float, normal_mm: float) -> float:
    """(rainfall / normal - 1) x 100, rounded to 2 decimals (Phase 2 ``rainfall_deviation_pct``)."""
    if normal_mm <= 0:
        raise ValueError("rainfall normal must be positive")
    if rainfall_mm < 0:
        raise ValueError("rainfall must be non-negative")
    return round((rainfall_mm / normal_mm - 1) * 100, 2)


def heat_stress_days(daily_tmax_c: Sequence[float], season_type: str) -> int:
    """Number of days with maximum temperature above the seasonal threshold (35 C Kharif, 32 C Rabi)."""
    thr = HEAT_THRESHOLD_C[season_type]
    arr = np.asarray(daily_tmax_c, dtype=float)
    if arr.size == 0 or not np.isfinite(arr).all():
        raise ValueError("daily maximum temperatures must be a non-empty series of finite numbers")
    return int((arr > thr).sum())


def spi_lognormal(rainfall_mm: float, normal_mm: float, cv: float) -> float:
    """SPI-like standardised rainfall for a log-normal seasonal total with coefficient of variation ``cv``.

    Matches the Phase 2 generator: ``z = (ln(rain / normal) + cv² / 2) / cv``.
    """
    if rainfall_mm <= 0 or normal_mm <= 0 or cv <= 0:
        raise ValueError("rainfall, normal and cv must be positive")
    return (math.log(rainfall_mm / normal_mm) + cv * cv / 2) / cv


def drought_index(spi: float, tmax_anomaly_c: float) -> float:
    """Regional drought index: ``max(0, -SPI) + 0.3 x max(0, temperature anomaly)`` (Phase 2)."""
    return max(0.0, -spi) + 0.3 * max(0.0, tmax_anomaly_c)


def drought_severity_level(index: float) -> int:
    """0 NONE, 1 MILD, 2 MODERATE, 3 SEVERE, 4 EXTREME (cuts 0.5, 1.0, 1.5, 2.0)."""
    if index < 0 or not math.isfinite(index):
        raise ValueError("drought index must be a finite non-negative number")
    return int(np.digitize(index, DROUGHT_CUTS))


def weather_indicators(seasons: list[WeatherSeason]) -> WeatherResult:
    """Aggregate the five history seasons into the model's weather and drought features."""
    by = {s.season_id: s for s in seasons}
    msgs: list[str] = []
    missing = [s for s in HISTORY_SEASONS if s not in by]
    if missing:
        return WeatherResult("insufficient_data", {}, [f"Weather records missing for seasons {missing}"])
    rows = [by[s] for s in HISTORY_SEASONS]
    imputed = [f"rainfall_deviation_pct:{r.season_id}" for r in rows if r.rainfall_imputed]
    calculated: list[str] = []
    values: dict[str, Any] = {}

    devs: list[float | None] = []
    for r in rows:
        dev = r.rainfall_deviation_pct
        if r.rainfall_mm is not None and r.rainfall_normal_mm is not None:
            calc = rainfall_deviation_pct(r.rainfall_mm, r.rainfall_normal_mm)
            if dev is not None and abs(calc - dev) > 0.05:
                msgs.append(f"{r.season_id}: supplied rainfall deviation {dev} disagrees with rainfall/normal "
                            f"({calc}); calculated value used")
            dev = calc
            calculated.append(f"rainfall_deviation_pct:{r.season_id}")
        devs.append(dev)
    if any(d is None for d in devs):
        msgs.append(f"Rainfall missing for seasons {[r.season_id for r, d in zip(rows, devs) if d is None]}; "
                    "rainfall features unavailable (no imputation applied)")
    else:
        d = np.array(devs, dtype=float)
        values.update({"rainfall_dev_mean_pct": round(float(d.mean()), 4),
                       "rainfall_dev_std_pct": round(float(d.std()), 4),
                       "rainfall_dev_min_pct": round(float(d.min()), 4)})

    def complete(attr: str) -> np.ndarray | None:
        vals = [getattr(r, attr) for r in rows]
        if any(v is None for v in vals):
            msgs.append(f"{attr} missing for seasons {[r.season_id for r, v in zip(rows, vals) if v is None]}")
            return None
        return np.array(vals, dtype=float)

    tmax, anom, heat = complete("tmax_mean_c"), complete("tmax_anomaly_c"), complete("heat_stress_days")
    if tmax is not None:
        values["tmax_mean_c"] = round(float(tmax.mean()), 4)
    if anom is not None:
        values["tmax_anomaly_std_c"] = round(float(anom.std()), 4)
    if heat is not None:
        values["heat_stress_days_mean"] = round(float(heat.mean()), 4)

    di = complete("drought_index")
    if di is not None:
        levels = []
        for r in rows:
            calc = drought_severity_level(r.drought_index)
            lvl = r.drought_severity_level
            # A supplied level may legitimately differ by one band when the index sits on a cut point
            # (the level was assigned before the index was rounded).
            if lvl is None:
                lvl = calc
                calculated.append(f"drought_severity_level:{r.season_id}")
            elif lvl != calc and (not 0 <= lvl <= 4 or min(abs(r.drought_index - c) for c in DROUGHT_CUTS) > 1e-3):
                msgs.append(f"{r.season_id}: supplied drought level {lvl} inconsistent with index "
                            f"{r.drought_index} (level {calc}); calculated level used")
                lvl = calc
            levels.append(lvl)
        lv = np.array(levels)
        values.update({"drought_index_mean": round(float(di.mean()), 4), "drought_index_max": round(float(di.max()), 4),
                       "drought_exposure_seasons": int((lv >= EXPOSURE_LEVEL).sum()),
                       "severe_drought_seasons": int((lv >= SEVERE_LEVEL).sum())})

    seasons_out = []
    for r, dev in zip(rows, devs, strict=True):
        row = r.to_dict()
        row["season_type"] = SEASON_TYPE[r.season_id]
        row["rainfall_deviation_pct"] = dev
        if r.drought_index is not None:
            row["drought_severity_class"] = ref.DROUGHT_CLASSES[drought_severity_level(r.drought_index)]
        seasons_out.append(row)
    ok = all(f in values for f in WEATHER_FEATURES)
    return WeatherResult("ok" if ok else "insufficient_data", values, msgs, seasons_out, imputed, calculated)
