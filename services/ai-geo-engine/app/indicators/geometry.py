"""Parcel geometry processing: WKT parsing, validation, CRS transformation, geodesic area, centroid.

Areas are never computed from longitude/latitude degrees. The primary area is geodesic on the
WGS84 ellipsoid (``pyproj.Geod.geometry_area_perimeter``); a planar area in the parcel's UTM zone
is reported as an independent cross-check. Invalid geometries are rejected, not repaired.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import shapely
from pyproj import CRS, Geod, Transformer
from pyproj.exceptions import CRSError
from shapely.errors import GEOSException
from shapely.geometry import MultiPolygon, Point, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.validation import explain_validity

WGS84_EPSG = 4326
GEOD = Geod(ellps="WGS84")
MAX_WKT_LENGTH = 200_000
MAX_VERTICES = 10_000
AREA_METHOD = "geodesic area on the WGS84 ellipsoid (pyproj.Geod)"
#: geodesic vs UTM planar area should agree closely for parcel-sized polygons.
AREA_CROSSCHECK_TOLERANCE = 0.01


@dataclass
class GeometryReport:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    geometry_type: str | None = None
    input_crs: str | None = None
    input_epsg: int | None = None
    transformed_to_wgs84: bool = False
    area_ha: float | None = None
    area_method: str = AREA_METHOD
    utm_epsg: int | None = None
    utm_area_ha: float | None = None
    perimeter_m: float | None = None
    centroid_lon: float | None = None
    centroid_lat: float | None = None
    bounds_wgs84: list[float] | None = None
    vertex_count: int | None = None
    wkt_wgs84: str | None = None
    geometry: BaseGeometry | None = field(default=None, repr=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "geometry_type": self.geometry_type,
            "area_ha": self.area_ha,
            "area_method": self.area_method if self.area_ha is not None else None,
            "utm_cross_check": {"epsg": self.utm_epsg, "area_ha": self.utm_area_ha} if self.utm_epsg else None,
            "perimeter_m": self.perimeter_m,
            "centroid": {"lon": self.centroid_lon, "lat": self.centroid_lat} if self.centroid_lon is not None
            else None,
            "bounds_wgs84": self.bounds_wgs84,
            "vertex_count": self.vertex_count,
            "crs": {
                "input": self.input_crs,
                "input_epsg": self.input_epsg,
                "output_epsg": WGS84_EPSG,
                "transformed_to_wgs84": self.transformed_to_wgs84,
                "axis_order": "longitude, latitude",
            },
            "errors": self.errors,
            "warnings": self.warnings,
            "wkt_wgs84": self.wkt_wgs84,
        }


def utm_epsg_for(lon: float, lat: float) -> int:
    """EPSG code of the WGS84 / UTM zone containing (lon, lat)."""
    zone = min(60, max(1, int((lon + 180) // 6) + 1))
    return (32600 if lat >= 0 else 32700) + zone


def apply_transformer(geom: BaseGeometry, transformer: Transformer) -> BaseGeometry:
    """Reproject every coordinate of ``geom`` with a pyproj transformer (always_xy)."""
    return shapely.transform(geom, transformer.transform, interleaved=False)


def to_wgs84(geom: BaseGeometry, epsg: int) -> BaseGeometry:
    if epsg == WGS84_EPSG:
        return geom
    tr = Transformer.from_crs(epsg, WGS84_EPSG, always_xy=True)
    return apply_transformer(geom, tr)


def project(geom: BaseGeometry, from_epsg: int, to_epsg: int) -> BaseGeometry:
    tr = Transformer.from_crs(from_epsg, to_epsg, always_xy=True)
    return apply_transformer(geom, tr)


def geodesic_area_perimeter(geom_wgs84: BaseGeometry) -> tuple[float, float]:
    """(area m², perimeter m) on the WGS84 ellipsoid; orientation-independent, holes subtracted.

    pyproj sums signed ring areas, so rings are first normalised to counter-clockwise exteriors and
    clockwise holes (otherwise a hole drawn in the same direction as its shell would be *added*).
    """
    area, perim = GEOD.geometry_area_perimeter(shapely.orient_polygons(geom_wgs84, exterior_cw=False))
    return abs(area), perim


def _coord_problems(geom: BaseGeometry) -> list[str]:
    minx, miny, maxx, maxy = geom.bounds
    problems = []
    if not all(math.isfinite(v) for v in (minx, miny, maxx, maxy)):
        return ["Coordinates must be finite numbers"]
    if minx < -180 or maxx > 180:
        problems.append(f"Longitude out of range [-180, 180] (found {minx:.6f} .. {maxx:.6f})")
    if miny < -90 or maxy > 90:
        hint = " – coordinates may be in latitude, longitude order; WKT requires longitude latitude" \
            if -90 <= minx and maxx <= 90 else ""
        problems.append(f"Latitude out of range [-90, 90] (found {miny:.6f} .. {maxy:.6f}){hint}")
    return problems


def analyse_geometry(wkt: str, crs_epsg: int = WGS84_EPSG, *, min_area_ha: float = 0.01,
                     max_area_ha: float = 100.0, declared_area_ha: float | None = None) -> GeometryReport:
    """Parse, validate and measure a parcel boundary. Never raises for bad input; see ``report.errors``."""
    rep = GeometryReport(valid=False)
    if not isinstance(wkt, str) or not wkt.strip():
        rep.errors.append("Parcel boundary WKT is empty")
        return rep
    if len(wkt) > MAX_WKT_LENGTH:
        rep.errors.append(f"WKT exceeds {MAX_WKT_LENGTH} characters")
        return rep
    try:
        crs = CRS.from_epsg(int(crs_epsg))
    except (CRSError, ValueError, TypeError):
        rep.errors.append(f"Unknown or unsupported CRS EPSG:{crs_epsg}")
        return rep
    rep.input_epsg, rep.input_crs = int(crs_epsg), f"EPSG:{int(crs_epsg)} ({crs.name})"
    if not (crs.is_geographic or crs.is_projected):
        rep.errors.append(f"EPSG:{crs_epsg} is neither a geographic nor a projected 2D CRS")
        return rep

    try:
        geom = shapely.from_wkt(wkt.strip())
    except (GEOSException, ValueError, TypeError) as exc:
        rep.errors.append(f"Malformed WKT: {str(exc).splitlines()[0][:200]}")
        return rep
    rep.geometry_type = geom.geom_type
    if not isinstance(geom, (Polygon, MultiPolygon)):
        rep.errors.append(f"Parcel boundary must be a POLYGON or MULTIPOLYGON, got {geom.geom_type.upper()}")
        return rep
    if geom.is_empty:
        rep.errors.append("Parcel geometry is empty")
        return rep
    if geom.has_z:
        geom = shapely.force_2d(geom)
        rep.warnings.append("Z coordinates were ignored (2D processing)")
    rep.vertex_count = int(shapely.get_num_coordinates(geom))
    if rep.vertex_count > MAX_VERTICES:
        rep.errors.append(f"Geometry has {rep.vertex_count} vertices; maximum is {MAX_VERTICES}")
        return rep

    if crs.is_geographic and int(crs_epsg) != WGS84_EPSG:
        rep.warnings.append(f"Geographic CRS EPSG:{crs_epsg} transformed to EPSG:4326")
    if crs.is_geographic:
        problems = _coord_problems(geom)
        if problems:
            rep.errors += problems
            return rep
    try:
        geom84 = to_wgs84(geom, int(crs_epsg))
    except Exception as exc:  # pyproj raises several exception types for impossible transforms
        rep.errors.append(f"Could not transform EPSG:{crs_epsg} to EPSG:4326: {exc}")
        return rep
    rep.transformed_to_wgs84 = int(crs_epsg) != WGS84_EPSG
    problems = _coord_problems(geom84)
    if problems:
        rep.errors += [f"After transformation: {p}" for p in problems]
        return rep

    if not geom84.is_valid:
        rep.errors.append(f"Invalid polygon geometry: {explain_validity(geom84)}")
        return rep
    minx, miny, maxx, maxy = geom84.bounds
    if maxx - minx > 1.0 or maxy - miny > 1.0:
        rep.errors.append("Parcel spans more than 1 degree; not a plausible farm parcel")
        return rep

    area_m2, perim_m = geodesic_area_perimeter(geom84)
    rep.area_ha = round(area_m2 / 10_000, 6)
    rep.perimeter_m = round(perim_m, 2)
    c84 = geom84.centroid
    rep.utm_epsg = utm_epsg_for(c84.x, c84.y)
    geom_utm = project(geom84, WGS84_EPSG, rep.utm_epsg)
    rep.utm_area_ha = round(geom_utm.area / 10_000, 6)
    centroid = project(geom_utm.centroid, rep.utm_epsg, WGS84_EPSG)  # planar centroid, back to lon/lat
    rep.centroid_lon, rep.centroid_lat = round(centroid.x, 7), round(centroid.y, 7)
    rep.bounds_wgs84 = [round(v, 7) for v in geom84.bounds]
    rep.wkt_wgs84 = shapely.to_wkt(geom84, rounding_precision=7)
    rep.geometry = geom84

    if rep.area_ha > 0 and abs(rep.utm_area_ha / rep.area_ha - 1) > AREA_CROSSCHECK_TOLERANCE:
        rep.warnings.append(f"UTM planar area differs from geodesic area by more than "
                            f"{AREA_CROSSCHECK_TOLERANCE:.0%}")
    if rep.area_ha < min_area_ha:
        rep.errors.append(f"Unrealistic parcel area {rep.area_ha:.4f} ha (minimum {min_area_ha} ha)")
    elif rep.area_ha > max_area_ha:
        rep.errors.append(f"Unrealistic parcel area {rep.area_ha:.2f} ha (maximum {max_area_ha} ha)")
    if not (6.0 <= rep.centroid_lat <= 37.5 and 68.0 <= rep.centroid_lon <= 97.5):
        rep.warnings.append("Parcel centroid lies outside the approximate bounding box of India")
    if declared_area_ha is not None and declared_area_ha > 0 and rep.area_ha > 0:
        diff = rep.area_ha / declared_area_ha - 1
        if abs(diff) > 0.10:
            rep.warnings.append(f"Calculated area {rep.area_ha:.3f} ha differs from the declared "
                                f"{declared_area_ha:.3f} ha by {diff:+.1%}")
    rep.valid = not rep.errors
    if not rep.valid:
        rep.geometry = None
    return rep


def centroid_point(rep: GeometryReport) -> Point:
    if rep.centroid_lon is None or rep.centroid_lat is None:
        raise ValueError("Geometry report has no centroid")
    return Point(rep.centroid_lon, rep.centroid_lat)
