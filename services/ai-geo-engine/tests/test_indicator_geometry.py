"""Phase 4 – parcel geometry validation, area, CRS transformation and centroid."""

from __future__ import annotations

import pytest
from pyproj import Geod

from app.indicators.geometry import analyse_geometry, utm_epsg_for
from tests.indicator_fixtures import PARCEL_UTM, UTM, parcel_wkt_wgs84

SQUARE_UTM = "POLYGON((500000 3400000, 500100 3400000, 500100 3400100, 500000 3400100, 500000 3400000))"


class TestValidGeometry:
    def test_synthetic_parcel_wkt(self, synthetic_provider) -> None:
        rec = synthetic_provider.parcel(next(iter(synthetic_provider._parcels)))
        rep = analyse_geometry(rec.boundary_wkt, rec.crs_epsg, declared_area_ha=rec.declared_area_ha)
        assert rep.valid and rep.geometry_type == "Polygon"
        # Phase 2 sized boundaries with a spherical approximation: geodesic area ~0.5 % smaller.
        assert rep.area_ha == pytest.approx(rec.declared_area_ha, rel=0.01)
        assert rep.utm_area_ha == pytest.approx(rep.area_ha, rel=0.005)
        assert not rep.errors

    def test_known_area_projected_input(self) -> None:
        rep = analyse_geometry(SQUARE_UTM, UTM)
        assert rep.valid and rep.transformed_to_wgs84
        assert rep.utm_area_ha == pytest.approx(1.0, abs=1e-6)  # exactly 100 m x 100 m in UTM 43N
        # geodesic area differs only by the UTM scale factor (k0 = 0.9996 near the central meridian)
        assert rep.area_ha == pytest.approx(1.0 / 0.9996**2, rel=1e-3)

    def test_area_not_from_degrees(self) -> None:
        wkt = "POLYGON((75.7 30.95, 75.701 30.95, 75.701 30.951, 75.7 30.951, 75.7 30.95))"
        rep = analyse_geometry(wkt)
        expected = abs(Geod(ellps="WGS84").polygon_area_perimeter([75.7, 75.701, 75.701, 75.7],
                                                                  [30.95, 30.95, 30.951, 30.951])[0]) / 1e4
        assert rep.area_ha == pytest.approx(expected, rel=1e-6)
        assert 1.0 < rep.area_ha < 1.1  # a 0.001 deg square is ~1.06 ha at 31 N, not 1e-6 "square degrees"

    def test_orientation_and_holes(self) -> None:
        cw = "POLYGON((75.7 30.95, 75.7 30.951, 75.701 30.951, 75.701 30.95, 75.7 30.95))"
        ccw = "POLYGON((75.7 30.95, 75.701 30.95, 75.701 30.951, 75.7 30.951, 75.7 30.95))"
        assert analyse_geometry(cw).area_ha == pytest.approx(analyse_geometry(ccw).area_ha)
        holed = ("POLYGON((75.7 30.95, 75.702 30.95, 75.702 30.952, 75.7 30.952, 75.7 30.95),"
                 "(75.7005 30.9505, 75.7015 30.9505, 75.7015 30.9515, 75.7005 30.9515, 75.7005 30.9505))")
        outer = "POLYGON((75.7 30.95, 75.702 30.95, 75.702 30.952, 75.7 30.952, 75.7 30.95))"
        assert analyse_geometry(holed).area_ha == pytest.approx(analyse_geometry(outer).area_ha * 0.75, rel=1e-3)

    def test_multipolygon(self) -> None:
        wkt = ("MULTIPOLYGON(((75.7 30.95, 75.701 30.95, 75.701 30.951, 75.7 30.951, 75.7 30.95)),"
               "((75.703 30.95, 75.704 30.95, 75.704 30.951, 75.703 30.951, 75.703 30.95)))")
        rep = analyse_geometry(wkt)
        assert rep.valid and rep.geometry_type == "MultiPolygon" and 2.0 < rep.area_ha < 2.2

    def test_centroid_and_transform_roundtrip(self) -> None:
        rep = analyse_geometry(parcel_wkt_wgs84())
        assert rep.valid
        # centroid of the UTM square (560150, 3424150) transformed back to lon/lat
        from pyproj import Transformer

        lon, lat = Transformer.from_crs(UTM, 4326, always_xy=True).transform(560150, 3424150)
        assert rep.centroid_lon == pytest.approx(lon, abs=1e-6) and rep.centroid_lat == pytest.approx(lat, abs=1e-6)
        assert rep.area_ha == pytest.approx(PARCEL_UTM.area / 1e4 / 0.99962**2, rel=2e-3)

    def test_utm_zone(self) -> None:
        assert utm_epsg_for(75.7, 30.9) == 32643
        assert utm_epsg_for(88.3, 22.5) == 32645
        assert utm_epsg_for(-70.0, -33.0) == 32719

    def test_declared_area_mismatch_warns(self) -> None:
        rep = analyse_geometry(SQUARE_UTM, UTM, declared_area_ha=2.0)
        assert rep.valid and any("differs from the declared" in w for w in rep.warnings)

    def test_z_coordinates_dropped(self) -> None:
        rep = analyse_geometry("POLYGON Z((75.7 30.95 200, 75.701 30.95 200, 75.701 30.951 200, 75.7 30.95 200))")
        assert rep.valid and any("Z coordinates" in w for w in rep.warnings)


class TestInvalidGeometry:
    @pytest.mark.parametrize("wkt,fragment", [
        ("", "empty"),
        ("not wkt", "Malformed WKT"),
        ("POLYGON((75 30, 75.01 30.01))", "Malformed WKT"),
        ("POINT(75.7 30.95)", "POLYGON or MULTIPOLYGON"),
        ("LINESTRING(75.7 30.95, 75.8 30.96)", "POLYGON or MULTIPOLYGON"),
        ("POLYGON EMPTY", "empty"),
        ("POLYGON((75 30, 75.001 30.001, 75 30.001, 75.001 30, 75 30))", "Self-intersection"),
        ("POLYGON((190 30, 190.001 30, 190.001 30.001, 190 30))", "Longitude out of range"),
        ("POLYGON((75 95, 75.001 95, 75.001 95.001, 75 95))", "Latitude out of range"),
        ("POLYGON((75 30, 75.00001 30, 75.00001 30.00001, 75 30))", "Unrealistic parcel area"),
        ("POLYGON((75 30, 75.2 30, 75.2 30.2, 75 30.2, 75 30))", "Unrealistic parcel area"),
        ("POLYGON((70 20, 72 20, 72 22, 70 22, 70 20))", "more than 1 degree"),
    ])
    def test_rejected_with_message(self, wkt: str, fragment: str) -> None:
        rep = analyse_geometry(wkt)
        assert not rep.valid and rep.geometry is None
        assert any(fragment in e for e in rep.errors), rep.errors

    def test_unknown_crs(self) -> None:
        rep = analyse_geometry(SQUARE_UTM, 999999)
        assert not rep.valid and "Unknown or unsupported CRS" in rep.errors[0]

    def test_projected_coordinates_declared_as_wgs84(self) -> None:
        rep = analyse_geometry(SQUARE_UTM, 4326)
        assert not rep.valid and any("out of range" in e for e in rep.errors)

    def test_swapped_lat_lon_hint(self) -> None:
        rep = analyse_geometry("POLYGON((30.9 95.7, 30.901 95.7, 30.901 95.701, 30.9 95.7))")
        assert not rep.valid and "latitude, longitude order" in rep.errors[0]
