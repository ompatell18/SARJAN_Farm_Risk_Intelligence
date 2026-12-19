"""Benchmark engine: comparison, YES/NO findings, evidence quality, red flags.

Synthetic test inputs only; no real agricultural data is used.
"""

from __future__ import annotations

from app.benchmarks import BENCHMARK_REGISTRY_VERSION, build_benchmark_payload
from app.benchmarks.engine import (
    _compare,
    _evidence_quality,
    _finding_from,
    _red_flags,
)
from app.benchmarks.registry import (
    BASE_BENCHMARKS,
    crop_adjusted_ndvi_peak,
    district_rainfall_band_pct,
)


def _bench(indicator_id: str):
    for b in BASE_BENCHMARKS:
        if b.indicator_id == indicator_id:
            return b
    raise KeyError(indicator_id)


# ── Core comparison ────────────────────────────────────────────────────────────

def test_at_least_meets_and_below_classify_and_escalate():
    b = _bench("ndvi_mean")
    inside = _compare(b, 0.42, True, (0.40, None))
    assert inside["status"] == "MEETS" and inside["severity"] == "informational"

    below = _compare(b, 0.35, True, (0.40, None))                    # 12.5 % below → moderate
    assert below["status"] == "BELOW" and below["severity"] == "moderate"

    hard = _compare(b, 0.25, True, (0.40, None))                     # 37.5 % below → high
    assert hard["severity"] == "high"

    critical = _compare(b, 0.15, True, (0.40, None))                 # 62.5 % below → critical
    assert critical["severity"] == "critical"


def test_at_most_higher_is_worse_reports_above_status():
    b = _bench("drought_index_mean")                                  # at_most 0.30, higher is worse
    inside = _compare(b, 0.10, True, (None, 0.30))
    assert inside["status"] == "MEETS"
    bad = _compare(b, 0.70, True, (None, 0.30))                       # 133 % above threshold → high
    assert bad["status"] == "ABOVE" and bad["severity"] == "high"


def test_in_range_flags_either_side_and_calls_it_requires_attention():
    b = _bench("rainfall_deviation")
    assert _compare(b, 5.0, True, (-20.0, 20.0))["status"] == "MEETS"
    low = _compare(b, -60.0, True, (-20.0, 20.0))                     # 2x below band → high
    high = _compare(b, 60.0, True, (-20.0, 20.0))                     # 2x above band → high
    for r in (low, high):
        assert r["status"] == "REQUIRES_ATTENTION"
        assert r["severity"] in ("high", "critical")


def test_boolean_benchmark_handles_true_and_false():
    b = _bench("irrigation_available")
    yes = _compare(b, True, True, (None, None))
    no = _compare(b, False, True, (None, None))
    assert yes["status"] == "MEETS" and _finding_from(yes)["finding"] == "YES"
    assert no["status"] == "BELOW" and _finding_from(no)["finding"] == "NO"
    assert "rainfall only" in no["reason"]


def test_missing_value_becomes_insufficient_evidence_not_a_failure():
    b = _bench("ndvi_mean")
    r = _compare(b, None, False, b.acceptable)
    assert r["status"] == "INSUFFICIENT_DATA"
    assert _finding_from(r)["finding"] == "INSUFFICIENT_EVIDENCE"
    assert "not available" in r["reason"]


def test_non_numeric_observation_is_insufficient_evidence_not_an_error():
    b = _bench("ndvi_mean")
    r = _compare(b, "N/A", True, b.acceptable)
    assert r["status"] == "INSUFFICIENT_DATA"


# ── Contextualisation ─────────────────────────────────────────────────────────

def test_crop_peak_ndvi_adjusts_for_known_crops_and_falls_back_otherwise():
    assert crop_adjusted_ndvi_peak("RICE") == (0.68, None)             # 0.80 * 0.85
    assert crop_adjusted_ndvi_peak("PEARL_MILLET") == (0.493, None)    # 0.58 * 0.85
    assert crop_adjusted_ndvi_peak("UNKNOWN") is None
    assert crop_adjusted_ndvi_peak(None) is None


def test_district_rainfall_band_scales_with_local_variability():
    assert district_rainfall_band_pct("LDH") == (-22.0, 22.0)           # low-CV district
    assert district_rainfall_band_pct("SGN") == (-42.0, 42.0)           # high-CV Rajasthan district
    assert district_rainfall_band_pct(None) is None
    assert district_rainfall_band_pct("UNKNOWN_CODE") is None


# ── Evidence quality ──────────────────────────────────────────────────────────

def test_evidence_quality_synthetic_source_caps_source_verification():
    rows = [_insufficient_row(), _ok_row()]
    sections = _sections_with_recent_seasons()
    out = _evidence_quality(sections, rows,
                            {"uses_synthetic_data": True, "uses_unverified_supplied_data": False})
    assert out["factors"]["source_verification"] == 0.0
    assert out["classification"] in ("HIGH", "MODERATE", "LOW")        # not "INSUFFICIENT" for 1/2 missing
    assert "synthetic" in out["explanation"].lower()


def test_evidence_quality_many_insufficient_rows_turn_into_insufficient_classification():
    # 11 insufficient rows (over the 60 % floor) → INSUFFICIENT regardless of other factors
    rows = [_insufficient_row() for _ in range(15)]
    out = _evidence_quality(_sections_with_recent_seasons(), rows,
                            {"uses_synthetic_data": False})
    assert out["classification"] == "INSUFFICIENT"


def test_evidence_quality_recency_rewards_recent_seasons():
    with_recent = _evidence_quality({"seasonal_ndvi": {"seasons": [{"season_id": "KHARIF_2024"}]},
                                     "crop_vegetation_health": {}, "irrigation": {}},
                                    [_ok_row()], {"uses_synthetic_data": False})
    with_old = _evidence_quality({"seasonal_ndvi": {"seasons": [{"season_id": "KHARIF_2017"}]},
                                  "crop_vegetation_health": {}, "irrigation": {}},
                                 [_ok_row()], {"uses_synthetic_data": False})
    assert with_recent["factors"]["observation_recency"] > with_old["factors"]["observation_recency"]


# ── Red flags ─────────────────────────────────────────────────────────────────

def test_red_flags_sort_critical_first_and_drop_informational_and_insufficient_rows():
    critical = _row(severity="critical", status="BELOW")
    moderate = _row(severity="moderate", status="BELOW", indicator_id="irrigation_reliability")
    info = _row(severity="informational", status="MEETS")
    insufficient = _insufficient_row()
    flags = _red_flags([info, moderate, critical, insufficient])
    assert [f["severity"] for f in flags] == ["critical", "moderate"]
    assert flags[0]["indicator_id"] == critical["indicator_id"]
    assert flags[0]["recommended_follow_up"]                            # never empty


def test_red_flag_marks_illustrative_benchmark_source():
    r = _row(severity="high", status="BELOW")
    flags = _red_flags([r])
    assert flags[0]["is_illustrative_benchmark"] is True                # all current sources are illustrative


# ── End-to-end payload ────────────────────────────────────────────────────────

def test_build_benchmark_payload_assembles_all_four_blocks_and_version():
    sections = _complete_sections()
    parcel = {"district_code": "LDH"}
    req = {"financed_crop": "RICE", "financed_season": "KHARIF_2024", "uses_synthetic_data": True}
    out = build_benchmark_payload(sections, parcel, req)
    assert out["registry_version"] == BENCHMARK_REGISTRY_VERSION
    assert out["comparison_crop"] == "RICE"
    assert out["district_code"] == "LDH"
    assert len(out["benchmarks"]) == len(BASE_BENCHMARKS)
    assert len(out["findings"]) == len(BASE_BENCHMARKS)
    kinds = {f["finding"] for f in out["findings"]}
    assert "YES" in kinds and "NO" in kinds
    assert out["summary"]["total"] == len(BASE_BENCHMARKS)
    assert out["summary"]["meets"] + out["summary"]["below"] + out["summary"]["above"] \
        + out["summary"]["requires_attention"] + out["summary"]["insufficient"] == len(BASE_BENCHMARKS)
    # the comparison crop's peak-NDVI override made it in
    ndvi = next(b for b in out["benchmarks"] if b["indicator_id"] == "ndvi_peak")
    assert ndvi["expected_range"]["low"] == 0.68
    assert ndvi["crop_context"] == "RICE"
    # the district override kicked in on rainfall deviation
    rainfall = next(b for b in out["benchmarks"] if b["indicator_id"] == "rainfall_deviation")
    assert rainfall["expected_range"] == {"low": -22.0, "high": 22.0}


def test_build_benchmark_payload_without_crop_or_district_falls_back_to_defaults():
    out = build_benchmark_payload(_complete_sections(), parcel=None, request_context={})
    ndvi = next(b for b in out["benchmarks"] if b["indicator_id"] == "ndvi_peak")
    assert ndvi["expected_range"]["low"] == 0.55                        # the registry default
    assert ndvi["crop_context"] is None


# ── helpers ───────────────────────────────────────────────────────────────────

def _row(**over):
    base = {
        "indicator_id": "ndvi_mean", "label": "x", "section": "seasonal_ndvi", "value_key": "ndvi_mean_5s",
        "unit": "0-1", "op": "at_least", "higher_is": "better",
        "observed_value": 0.2, "expected_range": {"low": 0.4, "high": None},
        "source": {"id": "KSHETRAPAL_SYNTHETIC_GENERATOR_V3", "description": "…", "is_illustrative": True,
                   "reference_period": "…"},
        "note": "", "registry_version": BENCHMARK_REGISTRY_VERSION, "status": "BELOW",
        "severity": "moderate", "deviation": 0.2, "deviation_pct": 50.0, "reason": "…",
    }
    base.update(over)
    return base


def _ok_row():
    return _row(status="MEETS", severity="informational", observed_value=0.5, deviation=0.0, deviation_pct=0.0)


def _insufficient_row():
    return _row(status="INSUFFICIENT_DATA", severity="informational", observed_value=None,
                deviation=None, deviation_pct=None, indicator_id="rainfall_deviation")


def _sections_with_recent_seasons():
    return {
        "seasonal_ndvi": {"status": "ok", "values": {"ndvi_mean_5s": 0.5}, "seasons": [{"season_id": "KHARIF_2024"}]},
        "crop_vegetation_health": {"status": "ok", "values": {"vigour_mean_5s": 0.8}},
        "irrigation": {"status": "ok", "values": {"irrigation_available": True}},
    }


def _complete_sections():
    """A realistic set of indicator sections with a mix of MEETS / BELOW / missing values."""
    return {
        "seasonal_ndvi": {"status": "ok", "values": {
            "ndvi_mean_5s": 0.45, "ndvi_min_5s": 0.30, "ndvi_max_5s": 0.75,
            "ndvi_seasonal_std_5s": 0.08, "ndvi_intra_season_std_mean": 0.09, "ndvi_trend_slope": 0.0,
        }, "seasons": [{"season_id": "KHARIF_2024"}]},
        "crop_vegetation_health": {"status": "ok", "values": {
            "vigour_mean_5s": 0.60, "vigour_min_5s": 0.30, "vigour_std_5s": 0.10,
            "vigour_trend_slope": -0.01, "poor_vigour_seasons": 2, "primary_crop": "RICE",
        }, "seasons": []},
        "irrigation": {"status": "ok", "values": {
            "irrigation_available": True, "irrigation_type": "TUBEWELL",
            "irrigation_reliability": 0.80, "irrigated_area_fraction": 0.90,
            "water_availability_index": 0.70,
        }, "seasons": []},
        "rainfall_drought": {"status": "ok", "values": {
            "rainfall_dev_mean_pct": -35.0, "rainfall_dev_std_pct": 12.0, "rainfall_dev_min_pct": -50.0,
            "drought_index_mean": 0.40, "drought_index_max": 0.60,
            "drought_exposure_seasons": 2, "severe_drought_seasons": 1,
        }, "seasons": []},
        "temperature_heat_stress": {"status": "ok", "values": {
            "tmax_mean_c": 33.0, "tmax_anomaly_std_c": 0.8, "heat_stress_days_mean": 15,
        }, "seasons": []},
        "market_road_access": {"status": "ok", "values": {
            "distance_to_market_km": 8.0, "distance_to_paved_road_km": 1.5,
            "road_type": "paved", "road_access_index": 0.9, "market_access_index": 0.60,
        }, "seasons": []},
    }
