"""Local NDVI GeoTIFF provider.

``NDVI_RASTER_DIR`` must contain a ``catalog.json``::

    {
      "name": "my-ndvi-archive",
      "is_synthetic": false,                     # REQUIRED – true for generated/test rasters
      "source_description": "Sentinel-2 L2A NDVI composites prepared by ...",
      "sensor": "Sentinel-2 MSI",                # optional, descriptive only
      "value_scale": 1.0, "value_offset": 0.0,   # NDVI = stored value * scale + offset
      "acquisitions": [
        {"file": "kharif_2021/2021-07-15.tif", "season_id": "KHARIF_2021", "acquisition_date": "2021-07-15"}
      ]
    }

Each file is a single-band NDVI GeoTIFF with a CRS. Kshetrapal does not download imagery; it only
processes local files and reports the catalog's own declaration of whether they are synthetic.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from shapely.geometry.base import BaseGeometry

from app.indicators.errors import ProviderError
from app.indicators.providers.base import NDVIRasterSource, ProviderInfo
from app.indicators.seasons import HISTORY_SEASONS, OUTCOME_SEASON
from app.indicators.vegetation import AcquisitionNDVI, zonal_ndvi

logger = logging.getLogger(__name__)
CATALOG = "catalog.json"


class RasterNDVIProvider(NDVIRasterSource):
    def __init__(self, raster_dir: str | Path, *, min_pixel_coverage: float = 0.6) -> None:
        self.raster_dir = Path(raster_dir)
        self.min_pixel_coverage = min_pixel_coverage
        self.catalog: dict[str, Any] = {}
        self.error: str | None = None
        self.source_id = f"ndvi_raster_catalog:{self.raster_dir.name}"
        self.is_synthetic = True  # conservative until the catalog says otherwise

    def load(self) -> bool:
        try:
            self.catalog = self._read_catalog()
            self.is_synthetic = bool(self.catalog["is_synthetic"])
            self.source_id = f"ndvi_raster_catalog:{self.catalog['name']}"
            self.error = None
            return True
        except (ProviderError, OSError, ValueError, KeyError, TypeError) as exc:
            self.catalog, self.error = {}, str(exc)
            logger.warning("NDVI raster provider unavailable: %s", exc)
            return False

    @property
    def available(self) -> bool:
        return bool(self.catalog)

    def _read_catalog(self) -> dict[str, Any]:
        path = self.raster_dir / CATALOG
        if not path.exists():
            raise ProviderError(f"No {CATALOG} in {self.raster_dir}")
        cat = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(cat.get("is_synthetic"), bool):
            raise ProviderError(f"{CATALOG} must declare is_synthetic as true or false")
        if not cat.get("name") or not isinstance(cat.get("acquisitions"), list):
            raise ProviderError(f"{CATALOG} needs 'name' and an 'acquisitions' list")
        root = self.raster_dir.resolve()
        for a in cat["acquisitions"]:
            f = (self.raster_dir / a["file"]).resolve()
            if root not in f.parents:
                raise ProviderError(f"Acquisition file {a['file']!r} is outside the raster directory")
            if a["season_id"] == OUTCOME_SEASON:
                raise ProviderError(f"Acquisition {a['file']!r} belongs to the outcome season {OUTCOME_SEASON}")
            if not f.exists():
                raise ProviderError(f"Acquisition file {a['file']!r} not found")
        float(cat.get("value_scale", 1.0)), float(cat.get("value_offset", 0.0))
        return cat

    def info(self) -> ProviderInfo:
        acq = self.catalog.get("acquisitions", [])
        return ProviderInfo(
            name=self.source_id, kind="ndvi_raster", domains=["ndvi"], available=self.available,
            is_synthetic=self.is_synthetic if self.available else None,
            detail=self.error or f"{len(acq)} local NDVI GeoTIFF acquisitions "
                                 f"({'declared SYNTHETIC' if self.is_synthetic else 'declared real by catalog'})",
            metadata={"raster_dir": str(self.raster_dir), "sensor": self.catalog.get("sensor"),
                      "source_description": self.catalog.get("source_description"),
                      "seasons": sorted({a["season_id"] for a in acq})} if self.available else {},
        )

    def acquisitions(self, geometry_wgs84: BaseGeometry, season_ids: list[str] | None = None
                     ) -> dict[str, list[AcquisitionNDVI]]:
        if not self.available:
            raise ProviderError(self.error or "raster provider not loaded")
        seasons = season_ids or list(HISTORY_SEASONS)
        scale = float(self.catalog.get("value_scale", 1.0))
        offset = float(self.catalog.get("value_offset", 0.0))
        out: dict[str, list[AcquisitionNDVI]] = {s: [] for s in seasons}
        for a in self.catalog["acquisitions"]:
            if a["season_id"] not in out:
                continue
            out[a["season_id"]].append(zonal_ndvi(
                self.raster_dir / a["file"], geometry_wgs84, season_id=a["season_id"], acquisition_id=a["file"],
                acquisition_date=a.get("acquisition_date"), scale=scale, offset=offset,
                min_coverage=self.min_pixel_coverage))
        return out
