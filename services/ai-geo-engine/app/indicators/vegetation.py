"""NDVI and crop-vegetation indicators.

Two levels, matching the Phase 2 definitions exactly:

1. **Season level** – a season is a time series of acquisitions. For each acquisition the parcel's
   NDVI is the mean of the valid raster pixels intersecting the parcel (:func:`zonal_ndvi`). The
   season's ``ndvi_mean / ndvi_min / ndvi_max / ndvi_std`` are the mean, minimum, maximum and
   population standard deviation of those per-acquisition parcel values
   (:func:`season_from_acquisitions`). This is what Phase 2 simulated as "acquisitions".
2. **History level** – the five history seasons are aggregated into the model features
   (:func:`vegetation_indicators`), using the same formulas as
   ``app/datasets/synthetic/features.py``.

Crop vigour for a cropped season is ``season ndvi_max / reference healthy peak NDVI of the crop``
(Phase 2 ``crop_vigour_index``). Missing values are never imputed here: a season without enough
usable acquisitions makes the dependent features unavailable unless the data provider supplies an
explicitly flagged imputed value.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.errors import RasterioError
from rasterio.features import geometry_mask
from rasterio.windows import Window, from_bounds
from shapely.geometry import mapping
from shapely.geometry.base import BaseGeometry

from app.datasets.synthetic import reference as ref
from app.indicators.geometry import WGS84_EPSG, project
from app.indicators.seasons import HISTORY_SEASONS, N_HISTORY

POOR_VIGOUR_THRESHOLD = 0.70  # Phase 2 vigour class cut (POOR < 0.70)
NDVI_VALID_RANGE = (-1.0, 1.0)
VEGETATION_FEATURES = (
    "ndvi_mean_5s", "ndvi_min_5s", "ndvi_max_5s", "ndvi_seasonal_std_5s", "ndvi_intra_season_std_mean",
    "ndvi_trend_slope", "vigour_mean_5s", "vigour_min_5s", "vigour_std_5s", "vigour_trend_slope",
    "poor_vigour_seasons", "cropped_seasons", "fallow_seasons", "crop_diversity_count", "primary_crop",
)


@dataclass
class AcquisitionNDVI:
    """Zonal NDVI of one raster acquisition over one parcel."""

    acquisition_id: str
    season_id: str
    acquisition_date: str | None
    total_pixels: int
    valid_pixels: int
    coverage: float
    usable: bool
    mean: float | None = None
    min: float | None = None
    max: float | None = None
    std: float | None = None
    pixel_selection: str = "pixel centre inside parcel"
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SeasonNDVI:
    season_id: str
    ndvi_mean: float | None
    ndvi_min: float | None
    ndvi_max: float | None
    ndvi_std: float | None
    valid_observations: int | None = None
    scheduled_observations: int | None = None
    status: str = "ok"  # ok | insufficient_data
    imputed: bool = False
    reason: str | None = None

    @property
    def available(self) -> bool:
        return self.ndvi_mean is not None and self.status == "ok"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CropSeason:
    season_id: str
    crop_type: str
    vigour_index: float | None = None  # recorded/supplied; computed from NDVI when None
    vigour_imputed: bool = False


@dataclass
class VegetationResult:
    status: str
    values: dict[str, Any]
    messages: list[str] = field(default_factory=list)
    seasons: list[dict[str, Any]] = field(default_factory=list)
    imputed_items: list[str] = field(default_factory=list)


# ── raster processing ─────────────────────────────────────────────────────────


def zonal_ndvi(raster_path: str | Path, geometry_wgs84: BaseGeometry, *, season_id: str = "",
               acquisition_id: str | None = None, acquisition_date: str | None = None, scale: float = 1.0,
               offset: float = 0.0, min_coverage: float = 0.6) -> AcquisitionNDVI:
    """Zonal NDVI statistics for the parcel from a single-band NDVI GeoTIFF.

    Pixels whose centre lies inside the parcel are selected; if the parcel is smaller than a pixel
    (no centre inside), pixels touching the parcel are used instead and this is recorded. Valid
    pixels are finite, not nodata, and within [-1, 1] after ``value * scale + offset``.
    """
    acq = acquisition_id or Path(raster_path).name
    base = dict(acquisition_id=acq, season_id=season_id, acquisition_date=acquisition_date)
    try:
        with rasterio.open(raster_path) as src:
            if src.crs is None:
                return AcquisitionNDVI(**base, total_pixels=0, valid_pixels=0, coverage=0.0, usable=False,
                                       reason="raster has no CRS")
            epsg = src.crs.to_epsg()
            geom = geometry_wgs84 if epsg == WGS84_EPSG else project(geometry_wgs84, WGS84_EPSG, epsg) \
                if epsg else None
            if geom is None:
                return AcquisitionNDVI(**base, total_pixels=0, valid_pixels=0, coverage=0.0, usable=False,
                                       reason="raster CRS has no EPSG code")
            l, b, r, t = src.bounds
            gx0, gy0, gx1, gy1 = geom.bounds
            if gx1 <= l or gx0 >= r or gy1 <= b or gy0 >= t:
                return AcquisitionNDVI(**base, total_pixels=0, valid_pixels=0, coverage=0.0, usable=False,
                                       reason="parcel outside raster extent")
            frac = from_bounds(max(gx0, l), max(gy0, b), min(gx1, r), min(gy1, t), src.transform)
            # integer pixel window covering the parcel, padded by one pixel and clamped to the raster
            c0 = max(0, math.floor(frac.col_off) - 1)
            r0 = max(0, math.floor(frac.row_off) - 1)
            c1 = min(src.width, math.ceil(frac.col_off + frac.width) + 1)
            r1 = min(src.height, math.ceil(frac.row_off + frac.height) + 1)
            window = Window(c0, r0, c1 - c0, r1 - r0)
            data = src.read(1, window=window, masked=False).astype("float64")
            wtrans = src.window_transform(window)
            nodata = src.nodata
            selection = "pixel centre inside parcel"
            inside = ~geometry_mask([mapping(geom)], out_shape=data.shape, transform=wtrans, all_touched=False)
            if not inside.any():
                inside = ~geometry_mask([mapping(geom)], out_shape=data.shape, transform=wtrans, all_touched=True)
                selection = "pixels touching parcel (parcel smaller than pixel centres)"
            partially_outside = not geom.within(_box(l, b, r, t))
    except (RasterioError, OSError, ValueError) as exc:
        return AcquisitionNDVI(**base, total_pixels=0, valid_pixels=0, coverage=0.0, usable=False,
                               reason=f"raster could not be read: {exc}")

    values = data[inside] * scale + offset
    raw = data[inside]
    valid = np.isfinite(values)
    if nodata is not None and np.isfinite(nodata):
        valid &= raw != nodata
    valid &= (values >= NDVI_VALID_RANGE[0]) & (values <= NDVI_VALID_RANGE[1])
    total, n_valid = int(inside.sum()), int(valid.sum())
    coverage = n_valid / total if total else 0.0
    res = AcquisitionNDVI(**base, total_pixels=total, valid_pixels=n_valid, coverage=round(coverage, 4),
                          usable=bool(total and coverage >= min_coverage), pixel_selection=selection)
    if partially_outside:
        res.reason = "parcel extends beyond raster extent; only covered pixels counted"
    if n_valid:
        v = values[valid]
        res.mean, res.min, res.max, res.std = (round(float(v.mean()), 4), round(float(v.min()), 4),
                                               round(float(v.max()), 4), round(float(v.std()), 4))
    if not res.usable:
        res.reason = (f"valid pixel coverage {coverage:.0%} below minimum {min_coverage:.0%}" if total
                      else "no raster pixels intersect the parcel")
    return res


def _box(l: float, b: float, r: float, t: float) -> BaseGeometry:
    from shapely.geometry import box

    return box(l, b, r, t)


def season_from_acquisitions(season_id: str, acquisitions: list[AcquisitionNDVI],
                             min_valid: int = 3) -> SeasonNDVI:
    """Temporal statistics of the per-acquisition parcel NDVI for one season."""
    usable = [a.mean for a in acquisitions if a.usable and a.mean is not None]
    n = len(usable)
    if n < min_valid:
        return SeasonNDVI(season_id, None, None, None, None, valid_observations=n,
                          scheduled_observations=len(acquisitions), status="insufficient_data",
                          reason=f"{n} usable acquisitions; at least {min_valid} required")
    arr = np.array(usable, dtype=float)
    return SeasonNDVI(season_id, round(float(arr.mean()), 4), round(float(arr.min()), 4),
                      round(float(arr.max()), 4), round(float(arr.std()), 4), valid_observations=n,
                      scheduled_observations=len(acquisitions))


# ── history aggregation (Phase 2 definitions) ─────────────────────────────────


def ols_slope(values: list[float], x: list[int]) -> float:
    """Least-squares slope of ``values`` against season index ``x``; 0 if undefined (Phase 2)."""
    if len(values) < 2:
        return 0.0
    xa, ya = np.array(x, dtype=float), np.array(values, dtype=float)
    dx = xa - xa.mean()
    sxx = float((dx * dx).sum())
    return float((dx * (ya - ya.mean())).sum() / sxx) if sxx > 0 else 0.0


def crop_peak_ndvi(crop: str) -> float | None:
    return ref.CROPS[crop].peak_ndvi if crop in ref.CROPS else None


def vegetation_indicators(ndvi: list[SeasonNDVI], crops: list[CropSeason]) -> VegetationResult:
    """Aggregate five history seasons of NDVI and crop records into the model's vegetation features."""
    msgs: list[str] = []
    by_n = {s.season_id: s for s in ndvi}
    by_c = {c.season_id: c for c in crops}
    imputed = [f"ndvi:{s.season_id}" for s in ndvi if s.imputed]
    seasons_out: list[dict[str, Any]] = []
    values: dict[str, Any] = {}

    for c in crops:
        if c.crop_type != ref.FALLOW and c.crop_type not in ref.CROPS:
            msgs.append(f"Unknown crop type {c.crop_type!r} in {c.season_id}")
    if msgs:
        return VegetationResult("invalid", {}, msgs)

    ndvi_ok = all(s in by_n and by_n[s].available for s in HISTORY_SEASONS)
    if ndvi_ok:
        mean_v = np.array([by_n[s].ndvi_mean for s in HISTORY_SEASONS], dtype=float)
        values.update({
            "ndvi_mean_5s": round(float(mean_v.mean()), 5),
            "ndvi_min_5s": round(float(min(by_n[s].ndvi_min for s in HISTORY_SEASONS)), 5),
            "ndvi_max_5s": round(float(max(by_n[s].ndvi_max for s in HISTORY_SEASONS)), 5),
            "ndvi_seasonal_std_5s": round(float(mean_v.std()), 5),
            "ndvi_intra_season_std_mean": round(float(np.mean([by_n[s].ndvi_std for s in HISTORY_SEASONS])), 5),
            "ndvi_trend_slope": round(ols_slope(list(mean_v), list(range(1, N_HISTORY + 1))), 5),
        })
    else:
        missing = [s for s in HISTORY_SEASONS if s not in by_n or not by_n[s].available]
        msgs.append(f"NDVI insufficient or missing for seasons {missing}; NDVI features unavailable "
                    "(no imputation applied)")

    crops_ok = all(s in by_c for s in HISTORY_SEASONS)
    if not crops_ok:
        msgs.append(f"Crop history missing for seasons {[s for s in HISTORY_SEASONS if s not in by_c]}; "
                    "crop and vigour features unavailable")
    else:
        grown = [(i + 1, by_c[s]) for i, s in enumerate(HISTORY_SEASONS) if by_c[s].crop_type != ref.FALLOW]
        names = [c.crop_type for _, c in grown]
        counts = {c: names.count(c) for c in dict.fromkeys(names)}
        values.update({
            "cropped_seasons": len(grown),
            "fallow_seasons": N_HISTORY - len(grown),
            "crop_diversity_count": len(counts),
            "primary_crop": max(counts, key=lambda k: counts[k]) if counts else ref.FALLOW,
        })
        vig, vig_x, vig_missing = [], [], []
        for idx, c in grown:
            v = c.vigour_index
            if v is None:
                s = by_n.get(c.season_id)
                peak = crop_peak_ndvi(c.crop_type)
                if s is not None and s.available and peak:
                    v = s.ndvi_max / peak
                    if s.imputed:
                        imputed.append(f"vigour:{c.season_id} (from imputed NDVI)")
            elif c.vigour_imputed:
                imputed.append(f"vigour:{c.season_id}")
            if v is None:
                vig_missing.append(c.season_id)
            else:
                vig.append(float(v))
                vig_x.append(idx)
        if not grown:
            msgs.append("All history seasons fallow: crop vigour is not applicable; vigour features unavailable")
        elif vig_missing:
            msgs.append(f"Crop vigour unavailable for cropped seasons {vig_missing}; vigour features unavailable")
        else:
            arr = np.array(vig)
            values.update({
                "vigour_mean_5s": round(float(arr.mean()), 5),
                "vigour_min_5s": round(float(arr.min()), 5),
                "vigour_std_5s": round(float(arr.std()), 5),
                "vigour_trend_slope": round(ols_slope(vig, vig_x), 5),
                "poor_vigour_seasons": int((arr < POOR_VIGOUR_THRESHOLD).sum()),
            })

    for s in HISTORY_SEASONS:
        row: dict[str, Any] = {"season_id": s}
        if s in by_n:
            row.update({k: v for k, v in by_n[s].to_dict().items() if k != "season_id"})
        if s in by_c:
            c = by_c[s]
            row["crop_type"] = c.crop_type
            peak = crop_peak_ndvi(c.crop_type)
            if c.vigour_index is not None:
                row["vigour_index"] = round(c.vigour_index, 4)
            elif peak and s in by_n and by_n[s].available:
                row["vigour_index"] = round(by_n[s].ndvi_max / peak, 4)
        seasons_out.append(row)

    complete = all(f in values for f in VEGETATION_FEATURES)
    status = "ok" if complete else ("insufficient_data" if values or msgs else "unavailable")
    return VegetationResult(status, values, msgs, seasons_out, imputed)
