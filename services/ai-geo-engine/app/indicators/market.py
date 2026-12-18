"""Market-accessibility indicators.

Distances are geodesic (WGS84 ellipsoid):

* parcel centroid -> nearest market point: ``pyproj.Geod.inv``;
* parcel centroid -> nearest road line: the lines are projected to an azimuthal-equidistant CRS
  centred on the centroid, in which distances *from the centre* are true geodesic distances.

Phase 2 defines ``distance_to_market_km`` as a road (network) distance. A straight-line distance
computed here is shorter than the road distance, so it is flagged when used for the model.
The two indices use the Phase 2 formulas.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from pyproj import CRS, Transformer
from shapely.geometry import Point
from shapely.geometry.base import BaseGeometry

from app.datasets.synthetic import reference as ref
from app.indicators.geometry import GEOD, apply_transformer

MARKET_FEATURES = ("distance_to_market_km", "distance_to_paved_road_km", "road_access_index",
                   "market_access_index", "road_type")
PAVED = "PAVED_ALL_WEATHER"
STRAIGHT_LINE_WARNING = (
    "distance_to_market_km is a straight-line geodesic distance; the Phase 3 model was trained on road "
    "(network) distance, so this value under-states travel distance"
)


@dataclass
class MarketResult:
    status: str
    values: dict[str, Any]
    messages: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)


def geodesic_distance_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    _, _, d = GEOD.inv(lon1, lat1, lon2, lat2)
    return d / 1000.0


def nearest_point_km(origin: Point, points: list[tuple[str, Point]]) -> tuple[str, float]:
    if not points:
        raise ValueError("no points supplied")
    best = min(((pid, geodesic_distance_km(origin.x, origin.y, p.x, p.y)) for pid, p in points), key=lambda t: t[1])
    return best


def distance_to_geometry_km(origin: Point, geom_wgs84: BaseGeometry) -> float:
    """Geodesic distance from ``origin`` to the nearest point of a line/polygon (AEQD projection)."""
    aeqd = CRS.from_proj4(f"+proj=aeqd +lat_0={origin.y} +lon_0={origin.x} +datum=WGS84 +units=m +no_defs")
    tr = Transformer.from_crs(4326, aeqd, always_xy=True)
    return apply_transformer(geom_wgs84, tr).distance(Point(0, 0)) / 1000.0


def road_access_index(road_type: str, paved_distance_km: float) -> float:
    """Road-type score x exp(-paved distance / 8 km) (Phase 2)."""
    if road_type not in ref.ROAD_TYPE_SCORE:
        raise ValueError(f"unknown road type {road_type!r}")
    if paved_distance_km < 0:
        raise ValueError("distance must be non-negative")
    return ref.ROAD_TYPE_SCORE[road_type] * math.exp(-paved_distance_km / 8.0)


def market_access_index(market_distance_km: float, road_index: float) -> float:
    """0.6 x exp(-market distance / 30 km) + 0.4 x road access index (Phase 2)."""
    if market_distance_km < 0:
        raise ValueError("distance must be non-negative")
    return 0.6 * math.exp(-market_distance_km / 30.0) + 0.4 * road_index


def access_from_layers(centroid: Point, markets: list[tuple[str, Point]],
                       roads: list[tuple[str, str, BaseGeometry]]) -> MarketResult:
    """Compute all market-access indicators from point markets and typed road lines.

    ``road_type`` is the surface class of the nearest road of any class; ``distance_to_paved_road_km``
    is the distance to the nearest ``PAVED_ALL_WEATHER`` road.
    """
    msgs: list[str] = []
    details: dict[str, Any] = {"distance_method": "geodesic straight line from parcel centroid"}
    values: dict[str, Any] = {}
    if markets:
        mid, mkm = nearest_point_km(centroid, markets)
        values["distance_to_market_km"] = round(mkm, 2)
        details["nearest_market_id"] = mid
        msgs.append(STRAIGHT_LINE_WARNING)
    else:
        msgs.append("No market locations available; distance_to_market_km unavailable")
    if roads:
        dists = [(rid, rtype, distance_to_geometry_km(centroid, g)) for rid, rtype, g in roads]
        nearest = min(dists, key=lambda t: t[2])
        values["road_type"] = nearest[1]
        details["nearest_road_id"], details["nearest_road_km"] = nearest[0], round(nearest[2], 3)
        paved = [d for d in dists if d[1] == PAVED]
        if paved:
            pr = min(paved, key=lambda t: t[2])
            values["distance_to_paved_road_km"] = round(pr[2], 2)
            details["nearest_paved_road_id"] = pr[0]
        else:
            msgs.append("No paved all-weather road in the road layer; distance_to_paved_road_km unavailable")
    else:
        msgs.append("No road network available; road indicators unavailable")
    if "road_type" in values and "distance_to_paved_road_km" in values:
        values["road_access_index"] = round(road_access_index(values["road_type"],
                                                              values["distance_to_paved_road_km"]), 4)
        if "distance_to_market_km" in values:
            values["market_access_index"] = round(market_access_index(values["distance_to_market_km"],
                                                                      values["road_access_index"]), 4)
    ok = all(f in values for f in MARKET_FEATURES)
    return MarketResult("ok" if ok else "insufficient_data", values, msgs, details)


def access_from_record(rec: dict[str, Any]) -> MarketResult:
    """Validate recorded/supplied distances and road type; compute missing indices with Phase 2 formulas."""
    msgs, values = [], {}
    rt = rec.get("road_type")
    if rt is not None and rt not in ref.ROAD_TYPE_SCORE:
        return MarketResult("invalid", {}, [f"road_type {rt!r} not in {list(ref.ROAD_TYPES)}"])
    for f, hi in (("distance_to_market_km", 500.0), ("distance_to_paved_road_km", 200.0)):
        v = rec.get(f)
        if v is not None:
            if not 0 <= v <= hi:
                return MarketResult("invalid", {}, [f"{f} must be within [0, {hi}] (got {v})"])
            values[f] = round(float(v), 2)
    if rt is not None:
        values["road_type"] = rt
    calc = []
    for f in ("road_access_index", "market_access_index"):
        v = rec.get(f)
        if v is not None:
            if not 0 <= v <= 1:
                return MarketResult("invalid", {}, [f"{f} must be within [0, 1] (got {v})"])
            values[f] = round(float(v), 4)
    if "road_access_index" not in values and "road_type" in values and "distance_to_paved_road_km" in values:
        values["road_access_index"] = round(road_access_index(rt, values["distance_to_paved_road_km"]), 4)
        calc.append("road_access_index")
    if "market_access_index" not in values and "road_access_index" in values and "distance_to_market_km" in values:
        values["market_access_index"] = round(market_access_index(values["distance_to_market_km"],
                                                                  values["road_access_index"]), 4)
        calc.append("market_access_index")
    missing = [f for f in MARKET_FEATURES if f not in values]
    if missing:
        msgs.append(f"Market-access indicators unavailable: {missing}")
    return MarketResult("ok" if not missing else "insufficient_data", values, msgs,
                        {"calculated": calc} if calc else {})
