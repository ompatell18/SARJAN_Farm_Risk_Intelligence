"""Local GeoJSON market and road layers (EPSG:4326).

Each FeatureCollection must carry a top-level ``kshetrapal_metadata`` object declaring its origin::

    {"type": "FeatureCollection",
     "kshetrapal_metadata": {"name": "district-markets", "is_synthetic": false,
                         "source_description": "APMC market list geocoded by ..."},
     "features": [...]}

Markets: ``Point`` features with a ``market_id`` property. Roads: ``LineString`` /
``MultiLineString`` features with ``road_id`` and ``road_type`` (PAVED_ALL_WEATHER | GRAVEL | KUCHCHA).
Kshetrapal ships no real market or road data and never invents it.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from shapely.geometry import LineString, MultiLineString, Point, shape
from shapely.geometry.base import BaseGeometry

from app.datasets.synthetic import reference as ref
from app.indicators.errors import ProviderError
from app.indicators.providers.base import AccessLayerSource, ProviderInfo

logger = logging.getLogger(__name__)


def _read_layer(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("type") != "FeatureCollection":
        raise ProviderError(f"{path.name} is not a GeoJSON FeatureCollection")
    meta = data.get("kshetrapal_metadata") or {}
    if not isinstance(meta.get("is_synthetic"), bool) or not meta.get("name"):
        raise ProviderError(f"{path.name} must declare kshetrapal_metadata.name and kshetrapal_metadata.is_synthetic")
    return meta, data.get("features") or []


class VectorAccessProvider(AccessLayerSource):
    def __init__(self, markets_path: str | Path | None, roads_path: str | Path | None) -> None:
        self.markets_path = Path(markets_path) if markets_path else None
        self.roads_path = Path(roads_path) if roads_path else None
        self._markets: list[tuple[str, Point]] = []
        self._roads: list[tuple[str, str, BaseGeometry]] = []
        self.meta: dict[str, dict[str, Any]] = {}
        self.error: str | None = None
        self.source_id = "vector_access_layers"
        self.is_synthetic = True

    def load(self) -> bool:
        try:
            self._markets, self._roads, self.meta = [], [], {}
            if self.markets_path:
                meta, feats = _read_layer(self.markets_path)
                self.meta["markets"] = meta
                for i, f in enumerate(feats):
                    g = shape(f["geometry"])
                    if not isinstance(g, Point):
                        raise ProviderError(f"market feature {i} is not a Point")
                    self._validate_lonlat(g)
                    self._markets.append((str(f.get("properties", {}).get("market_id", f"market-{i}")), g))
            if self.roads_path:
                meta, feats = _read_layer(self.roads_path)
                self.meta["roads"] = meta
                for i, f in enumerate(feats):
                    g = shape(f["geometry"])
                    props = f.get("properties", {})
                    rtype = props.get("road_type")
                    if not isinstance(g, (LineString, MultiLineString)):
                        raise ProviderError(f"road feature {i} is not a LineString")
                    if rtype not in ref.ROAD_TYPE_SCORE:
                        raise ProviderError(f"road feature {i} has invalid road_type {rtype!r}")
                    self._validate_lonlat(g)
                    self._roads.append((str(props.get("road_id", f"road-{i}")), rtype, g))
            if not self.meta:
                raise ProviderError("no market or road layer configured")
            self.is_synthetic = any(m["is_synthetic"] for m in self.meta.values())
            self.source_id = "vector_access:" + "+".join(m["name"] for m in self.meta.values())
            self.error = None
            return True
        except (ProviderError, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            self._markets, self._roads, self.meta, self.error = [], [], {}, str(exc)
            logger.warning("Vector access provider unavailable: %s", exc)
            return False

    @staticmethod
    def _validate_lonlat(g: BaseGeometry) -> None:
        minx, miny, maxx, maxy = g.bounds
        if minx < -180 or maxx > 180 or miny < -90 or maxy > 90:
            raise ProviderError("layer coordinates must be EPSG:4326 longitude/latitude")

    @property
    def available(self) -> bool:
        return bool(self.meta)

    def info(self) -> ProviderInfo:
        return ProviderInfo(
            name=self.source_id, kind="vector_access", domains=["market_access"], available=self.available,
            is_synthetic=self.is_synthetic if self.available else None,
            detail=self.error or f"{len(self._markets)} market points, {len(self._roads)} road lines",
            metadata={"layers": self.meta} if self.available else {},
        )

    def markets(self) -> list[tuple[str, Point]]:
        return list(self._markets)

    def roads(self) -> list[tuple[str, str, BaseGeometry]]:
        return list(self._roads)
