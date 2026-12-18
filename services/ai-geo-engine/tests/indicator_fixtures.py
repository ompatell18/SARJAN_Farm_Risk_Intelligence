"""Deterministic local test data for the Phase 4 indicator tests (no network, no real imagery).

All rasters and vector layers written here are TEST FIXTURES with hand-chosen values.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.transform import from_origin
from shapely.geometry import Polygon

from app.indicators.geometry import apply_transformer
from app.indicators.seasons import HISTORY_SEASONS

UTM = 32643  # WGS84 / UTM 43N (covers ~72-78 E)
# 100 m x 100 m parcel aligned to a 10 m pixel grid: x 560100..560200, y 3424100..3424200
PARCEL_UTM = Polygon([(560100, 3424100), (560200, 3424100), (560200, 3424200), (560100, 3424200)])
GRID_ORIGIN = (560000.0, 3424300.0)  # top-left; 40 x 40 pixels of 10 m
TO_WGS = Transformer.from_crs(UTM, 4326, always_xy=True)


def parcel_wkt_wgs84(poly: Polygon = PARCEL_UTM) -> str:
    return apply_transformer(poly, TO_WGS).wkt


def gradient(base: float) -> np.ndarray:
    """NDVI = base + 0.01 x column index (0..39)."""
    return (base + 0.01 * np.tile(np.arange(40, dtype="float32"), (40, 1))).astype("float32")


def write_raster(path: Path, data: np.ndarray, *, crs: int = UTM, nodata: float | None = -9999.0,
                 origin: tuple[float, float] = GRID_ORIGIN, res: float = 10.0, dtype: str = "float32") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(path, "w", driver="GTiff", height=data.shape[0], width=data.shape[1], count=1, dtype=dtype,
                       crs=f"EPSG:{crs}", transform=from_origin(origin[0], origin[1], res, res), nodata=nodata) as dst:
        dst.write(data.astype(dtype), 1)
    return path


def write_catalog(root: Path, *, is_synthetic: bool = True, n_acq: int = 3, base_by_season: dict | None = None,
                  origin: tuple[float, float] = GRID_ORIGIN) -> Path:
    """Five seasons x n_acq acquisitions; acquisition k of a season = gradient(base + 0.05 k)."""
    acqs = []
    for si, season in enumerate(HISTORY_SEASONS):
        base = (base_by_season or {}).get(season, 0.20 + 0.02 * si)
        for k in range(n_acq):
            rel = f"{season}/acq{k}.tif"
            write_raster(root / rel, gradient(base + 0.05 * k), origin=origin)
            acqs.append({"file": rel, "season_id": season, "acquisition_date": f"20{21 + si // 2}-0{k + 7}-15"})
    (root / "catalog.json").write_text(json.dumps({
        "name": "test-fixture-ndvi", "is_synthetic": is_synthetic,
        "source_description": "Hand-made test fixture rasters (not satellite data)",
        "acquisitions": acqs}), encoding="utf-8")
    return root
