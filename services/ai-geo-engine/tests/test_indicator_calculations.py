"""Phase 4 – NDVI raster processing, seasonal aggregation, weather/drought, irrigation and market access."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import shapely

from app.indicators.geometry import analyse_geometry
from app.indicators.irrigation import IrrigationRecord, irrigation_indicators, seasonal_water_availability, \
    validate_irrigation
from app.indicators.market import (
    access_from_layers,
    access_from_record,
    distance_to_geometry_km,
    geodesic_distance_km,
    market_access_index,
    road_access_index,
)
from app.indicators.providers.raster import RasterNDVIProvider
from app.indicators.seasons import HISTORY_SEASONS
from app.indicators.vegetation import (
    AcquisitionNDVI,
    CropSeason,
    SeasonNDVI,
    ols_slope,
    season_from_acquisitions,
    vegetation_indicators,
    zonal_ndvi,
)
from app.indicators.weather import (
    WeatherSeason,
    drought_index,
    drought_severity_level,
    heat_stress_days,
    rainfall_deviation_pct,
    spi_lognormal,
    weather_indicators,
)
from tests.indicator_fixtures import GRID_ORIGIN, UTM, gradient, parcel_wkt_wgs84, write_catalog, write_raster

STD_0_9 = float(np.std(np.arange(10))) * 0.01  # spatial std of a 10-column 0.01 gradient


@pytest.fixture(scope="module")
def parcel():
    rep = analyse_geometry(parcel_wkt_wgs84())
    assert rep.valid
    return rep.geometry


class TestZonalNdvi:
    def test_known_values_projected_raster(self, tmp_path: Path, parcel) -> None:
        f = write_raster(tmp_path / "a.tif", gradient(0.30))
        a = zonal_ndvi(f, parcel)
        assert a.usable and a.total_pixels == 100 and a.valid_pixels == 100 and a.coverage == 1.0
        assert a.mean == pytest.approx(0.445, abs=1e-4)  # columns 10..19
        assert a.min == pytest.approx(0.40, abs=1e-4) and a.max == pytest.approx(0.49, abs=1e-4)
        assert a.std == pytest.approx(STD_0_9, abs=1e-4)

    def test_wgs84_raster(self, tmp_path: Path, parcel) -> None:
        minx, miny, maxx, maxy = parcel.bounds
        data = np.full((60, 60), 0.62, dtype="float32")
        f = write_raster(tmp_path / "g.tif", data, crs=4326, origin=(minx - 0.0005, maxy + 0.0005), res=0.0001)
        a = zonal_ndvi(f, parcel)
        assert a.usable and a.mean == pytest.approx(0.62, abs=1e-6) and a.total_pixels > 50

    def test_nodata_and_coverage(self, tmp_path: Path, parcel) -> None:
        data = gradient(0.30)
        data[10:20, 10:15] = -9999.0  # half the parcel pixels are nodata (cloud mask)
        a = zonal_ndvi(write_raster(tmp_path / "n.tif", data), parcel, min_coverage=0.6)
        assert a.valid_pixels == 50 and a.coverage == 0.5 and not a.usable and "coverage" in a.reason
        assert a.mean == pytest.approx(0.47, abs=1e-4)  # columns 15..19 only
        assert zonal_ndvi(write_raster(tmp_path / "n2.tif", data), parcel, min_coverage=0.4).usable

    def test_out_of_range_values_invalid(self, tmp_path: Path, parcel) -> None:
        data = gradient(0.30)
        data[10:20, 10:12] = 3.0
        a = zonal_ndvi(write_raster(tmp_path / "r.tif", data, nodata=None), parcel)
        assert a.valid_pixels == 80

    def test_scaled_integer_raster(self, tmp_path: Path, parcel) -> None:
        data = (gradient(0.30) * 10000).round()
        f = write_raster(tmp_path / "i.tif", data, dtype="int16", nodata=-32768)
        a = zonal_ndvi(f, parcel, scale=0.0001)
        assert a.mean == pytest.approx(0.445, abs=1e-4)

    def test_parcel_outside_raster(self, tmp_path: Path, parcel) -> None:
        f = write_raster(tmp_path / "o.tif", gradient(0.3), origin=(GRID_ORIGIN[0] + 10_000, GRID_ORIGIN[1]))
        a = zonal_ndvi(f, parcel)
        assert not a.usable and a.total_pixels == 0 and "outside raster extent" in a.reason

    def test_partial_overlap(self, tmp_path: Path, parcel) -> None:
        f = write_raster(tmp_path / "p.tif", gradient(0.3)[:, :15], origin=GRID_ORIGIN)  # covers cols 0..14
        a = zonal_ndvi(f, parcel, min_coverage=0.4)
        assert a.total_pixels == 50 and "extends beyond raster extent" in a.reason

    def test_small_parcel_uses_touching_pixels(self, tmp_path: Path) -> None:
        tiny = analyse_geometry(parcel_wkt_wgs84(shapely.box(560101, 3424101, 560104, 3424104)), min_area_ha=0.0001)
        a = zonal_ndvi(write_raster(tmp_path / "t.tif", gradient(0.3)), tiny.geometry)
        assert a.total_pixels == 1 and "touching" in a.pixel_selection

    def test_unreadable_raster(self, tmp_path: Path, parcel) -> None:
        bad = tmp_path / "bad.tif"
        bad.write_text("not a tiff", encoding="utf-8")
        a = zonal_ndvi(bad, parcel)
        assert not a.usable and "could not be read" in a.reason


class TestSeasonalNdvi:
    def test_temporal_statistics(self) -> None:
        acq = [AcquisitionNDVI(f"a{k}", "S", None, 100, 100, 1.0, True, mean=m) for k, m in
               enumerate([0.3, 0.5, 0.7])]
        s = season_from_acquisitions("S", acq)
        assert (s.ndvi_mean, s.ndvi_min, s.ndvi_max) == (0.5, 0.3, 0.7)
        assert s.ndvi_std == pytest.approx(np.std([0.3, 0.5, 0.7]), abs=1e-4) and s.valid_observations == 3

    def test_insufficient_acquisitions(self) -> None:
        acq = [AcquisitionNDVI("a", "S", None, 100, 100, 1.0, True, mean=0.4),
               AcquisitionNDVI("b", "S", None, 100, 20, 0.2, False, mean=0.5)]
        s = season_from_acquisitions("S", acq, min_valid=3)
        assert s.status == "insufficient_data" and s.ndvi_mean is None and s.valid_observations == 1

    def test_raster_catalog_end_to_end(self, tmp_path: Path, parcel) -> None:
        prov = RasterNDVIProvider(write_catalog(tmp_path))
        assert prov.load() and prov.is_synthetic
        acq = prov.acquisitions(parcel)
        assert set(acq) == set(HISTORY_SEASONS) and all(len(v) == 3 for v in acq.values())
        seasons = [season_from_acquisitions(s, acq[s]) for s in HISTORY_SEASONS]
        for i, s in enumerate(seasons):
            base = 0.20 + 0.02 * i
            assert s.ndvi_mean == pytest.approx(base + 0.195, abs=1e-4)
            assert s.ndvi_min == pytest.approx(base + 0.145, abs=1e-4)
            assert s.ndvi_max == pytest.approx(base + 0.245, abs=1e-4)
            assert s.ndvi_std == pytest.approx(0.05 * np.std([0, 1, 2]), abs=1e-4)

    def test_history_aggregation_formulas(self) -> None:
        means = [0.40, 0.45, 0.50, 0.42, 0.60]
        ndvi = [SeasonNDVI(s, m, m - 0.2, m + 0.3, 0.1 + 0.01 * i) for i, (s, m) in enumerate(zip(HISTORY_SEASONS,
                                                                                             means, strict=True))]
        crops = [CropSeason(HISTORY_SEASONS[0], "COTTON"), CropSeason(HISTORY_SEASONS[1], "WHEAT"),
                 CropSeason(HISTORY_SEASONS[2], "COTTON"), CropSeason(HISTORY_SEASONS[3], "FALLOW"),
                 CropSeason(HISTORY_SEASONS[4], "COTTON")]
        r = vegetation_indicators(ndvi, crops)
        assert r.status == "ok"
        v = r.values
        assert v["ndvi_mean_5s"] == pytest.approx(np.mean(means), abs=1e-5)
        assert v["ndvi_min_5s"] == pytest.approx(0.20) and v["ndvi_max_5s"] == pytest.approx(0.90)
        assert v["ndvi_seasonal_std_5s"] == pytest.approx(np.std(means), abs=1e-5)
        assert v["ndvi_trend_slope"] == pytest.approx(np.polyfit(range(1, 6), means, 1)[0], abs=1e-5)
        assert (v["cropped_seasons"], v["fallow_seasons"], v["crop_diversity_count"], v["primary_crop"]) == \
            (4, 1, 2, "COTTON")
        from app.datasets.synthetic import reference as ref

        vig = [ndvi[i].ndvi_max / ref.CROPS[c.crop_type].peak_ndvi for i, c in enumerate(crops) if c.crop_type != "FALLOW"]
        assert v["vigour_mean_5s"] == pytest.approx(np.mean(vig), abs=1e-5)
        assert v["vigour_trend_slope"] == pytest.approx(np.polyfit([1, 2, 3, 5], vig, 1)[0], abs=1e-5)
        assert v["poor_vigour_seasons"] == sum(x < 0.70 for x in vig)

    def test_missing_season_makes_features_unavailable(self) -> None:
        ndvi = [SeasonNDVI(s, 0.5, 0.3, 0.7, 0.1) for s in HISTORY_SEASONS[:4]]
        ndvi.append(SeasonNDVI(HISTORY_SEASONS[4], None, None, None, None, status="insufficient_data"))
        crops = [CropSeason(s, "WHEAT", vigour_index=1.0) for s in HISTORY_SEASONS]
        r = vegetation_indicators(ndvi, crops)
        assert r.status == "insufficient_data" and "ndvi_mean_5s" not in r.values
        assert "vigour_mean_5s" in r.values  # recorded vigour still usable
        assert any("no imputation" in m for m in r.messages)

    def test_all_fallow_has_no_vigour(self) -> None:
        ndvi = [SeasonNDVI(s, 0.2, 0.1, 0.25, 0.02) for s in HISTORY_SEASONS]
        r = vegetation_indicators(ndvi, [CropSeason(s, "FALLOW") for s in HISTORY_SEASONS])
        assert r.status == "insufficient_data" and r.values["primary_crop"] == "FALLOW"
        assert "vigour_mean_5s" not in r.values

    def test_ols_slope_edge_cases(self) -> None:
        assert ols_slope([0.5], [1]) == 0.0
        assert ols_slope([1.0, 2.0], [1, 3]) == pytest.approx(0.5)


class TestWeather:
    def test_rainfall_deviation(self) -> None:
        assert rainfall_deviation_pct(80, 100) == -20.0
        assert rainfall_deviation_pct(41.6, 107.8) == -61.41  # Phase 2 record
        with pytest.raises(ValueError):
            rainfall_deviation_pct(10, 0)

    def test_heat_stress_days(self) -> None:
        assert heat_stress_days([34, 35, 35.1, 40], "KHARIF") == 2
        assert heat_stress_days([31, 32.5, 33], "RABI") == 2
        with pytest.raises(ValueError):
            heat_stress_days([], "RABI")

    def test_drought_index_and_levels(self) -> None:
        assert drought_index(-1.2, 0.5) == pytest.approx(1.35)
        assert drought_index(0.8, -1.0) == 0.0
        assert [drought_severity_level(x) for x in (0.0, 0.49, 0.5, 1.0, 1.49, 1.5, 2.0, 3.1)] == \
            [0, 0, 1, 2, 2, 3, 4, 4]
        assert spi_lognormal(100, 100, 0.25) == pytest.approx(0.125)

    def _seasons(self, **override) -> list[WeatherSeason]:
        rows = []
        for i, s in enumerate(HISTORY_SEASONS):
            rows.append(WeatherSeason(s, rainfall_mm=100 + 10 * i, rainfall_normal_mm=100.0, tmax_mean_c=30 + i,
                                      tmax_anomaly_c=[0.5, -0.2, 1.0, 0.0, 0.3][i], heat_stress_days=[10, 2, 20, 0, 8][i],
                                      drought_index=[0.2, 1.1, 1.6, 0.6, 2.2][i]))
        for k, v in override.items():
            setattr(rows[0], k, v)
        return rows

    def test_aggregation(self) -> None:
        r = weather_indicators(self._seasons())
        assert r.status == "ok"
        v = r.values
        dev = [0, 10, 20, 30, 40]
        assert v["rainfall_dev_mean_pct"] == 20 and v["rainfall_dev_min_pct"] == 0
        assert v["rainfall_dev_std_pct"] == pytest.approx(np.std(dev), abs=1e-4)
        assert v["tmax_mean_c"] == 32 and v["tmax_anomaly_std_c"] == pytest.approx(np.std([0.5, -0.2, 1, 0, 0.3]),
                                                                                    abs=1e-4)
        assert v["heat_stress_days_mean"] == 8
        assert v["drought_index_mean"] == pytest.approx(1.14) and v["drought_index_max"] == 2.2
        assert v["drought_exposure_seasons"] == 3 and v["severe_drought_seasons"] == 2

    def test_missing_rainfall_not_imputed(self) -> None:
        r = weather_indicators(self._seasons(rainfall_mm=None))
        assert r.status == "insufficient_data" and "rainfall_dev_mean_pct" not in r.values
        assert "tmax_mean_c" in r.values

    def test_inconsistent_supplied_deviation(self) -> None:
        r = weather_indicators(self._seasons(rainfall_deviation_pct=55.0))
        assert any("disagrees" in m for m in r.messages) and r.values["rainfall_dev_min_pct"] == 0

    def test_missing_season(self) -> None:
        assert weather_indicators(self._seasons()[:4]).status == "insufficient_data"

    def test_matches_phase2_interim(self, synthetic_provider, small_dataset_dir: Path) -> None:
        interim = pd.read_parquet(small_dataset_dir / "interim" / "weather_drought_indicators.parquet")
        for _, row in interim.head(200).iterrows():
            v = weather_indicators(synthetic_provider.weather_seasons(row["parcel_id"])).values
            for f in ("rainfall_dev_mean_pct", "rainfall_dev_std_pct", "tmax_anomaly_std_c", "drought_index_max",
                      "drought_exposure_seasons", "severe_drought_seasons", "heat_stress_days_mean"):
                assert v[f] == pytest.approx(row[f], abs=1e-4), f


class TestIrrigation:
    def test_valid_record(self) -> None:
        r = irrigation_indicators(IrrigationRecord(True, "TUBEWELL", 0.8, 0.7, 0.65))
        assert r.status == "ok" and r.values["water_availability_index"] == 0.65

    @pytest.mark.parametrize("rec,fragment", [
        (IrrigationRecord(True, "NONE", 0.0, 0.0, 0.5), "exactly when irrigation_type is NONE"),
        (IrrigationRecord(False, "NONE", 0.4, 0.0, 0.5), "must be 0 without irrigation"),
        (IrrigationRecord(True, "RIVER", 0.5, 0.5, 0.5), "not in"),
        (IrrigationRecord(True, "CANAL", 1.5, 0.5, 0.5), "within [0, 1]"),
        (IrrigationRecord(None, "CANAL", 0.5, 0.5), "missing"),
    ])
    def test_invalid_records(self, rec: IrrigationRecord, fragment: str) -> None:
        assert any(fragment in e for e in validate_irrigation(rec))
        assert irrigation_indicators(rec).status == "invalid"

    def test_seasonal_mean_and_missing(self) -> None:
        seasonal = {s: 0.5 + 0.1 * i for i, s in enumerate(HISTORY_SEASONS)}
        r = irrigation_indicators(IrrigationRecord(True, "CANAL", 0.7, 0.6, None, seasonal))
        assert r.values["water_availability_index"] == pytest.approx(0.7)
        r2 = irrigation_indicators(IrrigationRecord(True, "CANAL", 0.7, 0.6))
        assert r2.status == "insufficient_data" and "water_availability_index" not in r2.values

    def test_formula_matches_phase2_records(self, small_dataset_dir: Path) -> None:
        raw = small_dataset_dir / "raw"
        w = pd.read_parquet(raw / "weather_seasonal.parquet")
        irr = pd.read_parquet(raw / "irrigation.parquet").set_index("parcel_id")
        checked = 0
        for pid, g in list(w.groupby("parcel_id"))[:300]:
            if g["rainfall_mm"].isna().any():
                continue
            i = irr.loc[pid]
            calc = seasonal_water_availability(i.irrigation_reliability, i.irrigated_area_fraction, i.irrigation_type,
                                               dict(zip(g.season_id, g.rainfall_mm / g.rainfall_normal_mm)))
            for s, v in zip(g.season_id, g.water_availability_index, strict=True):
                assert calc[s] == pytest.approx(v, abs=0.005)
            checked += 1
        assert checked > 200


class TestMarket:
    def test_geodesic_distance(self) -> None:
        assert geodesic_distance_km(75, 30, 75, 31) == pytest.approx(110.86, abs=0.05)
        assert geodesic_distance_km(75, 0, 76, 0) == pytest.approx(111.32, abs=0.01)

    def test_distance_to_line(self) -> None:
        from shapely.geometry import LineString, Point

        origin = Point(75.0, 30.0)
        line = LineString([(75.01, 29.9), (75.01, 30.1)])
        assert distance_to_geometry_km(origin, line) == pytest.approx(geodesic_distance_km(75, 30, 75.01, 30), rel=1e-3)

    def test_indices(self) -> None:
        assert road_access_index("PAVED_ALL_WEATHER", 0.0) == 1.0
        assert road_access_index("GRAVEL", 8.0) == pytest.approx(0.65 * np.exp(-1))
        assert market_access_index(30.0, 0.5) == pytest.approx(0.6 * np.exp(-1) + 0.2)
        with pytest.raises(ValueError):
            road_access_index("DIRT", 1)

    def test_from_layers(self) -> None:
        from shapely.geometry import LineString, Point

        c = Point(75.0, 30.0)
        markets = [("M1", Point(75.0, 30.1)), ("M2", Point(75.0, 30.05))]
        roads = [("R1", "KUCHCHA", LineString([(75.002, 29.9), (75.002, 30.1)])),
                 ("R2", "PAVED_ALL_WEATHER", LineString([(75.03, 29.9), (75.03, 30.1)]))]
        r = access_from_layers(c, markets, roads)
        assert r.status == "ok" and r.details["nearest_market_id"] == "M2"
        assert r.values["road_type"] == "KUCHCHA"
        assert r.values["distance_to_market_km"] == pytest.approx(5.54, abs=0.02)
        assert r.values["distance_to_paved_road_km"] == pytest.approx(2.89, abs=0.02)
        assert r.values["road_access_index"] == pytest.approx(round(0.35 * np.exp(-r.values["distance_to_paved_road_km"] / 8), 4),
                                                              abs=1e-3)
        assert any("straight-line" in m for m in r.messages)

    def test_layers_missing_paved_road(self) -> None:
        from shapely.geometry import LineString, Point

        r = access_from_layers(Point(75, 30), [], [("R", "GRAVEL", LineString([(75.01, 29.9), (75.01, 30.1)]))])
        assert r.status == "insufficient_data" and "distance_to_paved_road_km" not in r.values

    def test_record_recomputes_indices_consistently(self, synthetic_provider) -> None:
        for pid in list(synthetic_provider._market)[:200]:
            rec = synthetic_provider.market(pid)
            calc = access_from_record({k: rec[k] for k in ("distance_to_market_km", "distance_to_paved_road_km",
                                                           "road_type")})
            assert calc.values["road_access_index"] == pytest.approx(rec["road_access_index"], abs=2e-3)
            assert calc.values["market_access_index"] == pytest.approx(rec["market_access_index"], abs=2e-3)

    def test_invalid_record(self) -> None:
        assert access_from_record({"road_type": "HIGHWAY"}).status == "invalid"
        assert access_from_record({"distance_to_market_km": -1}).status == "invalid"
