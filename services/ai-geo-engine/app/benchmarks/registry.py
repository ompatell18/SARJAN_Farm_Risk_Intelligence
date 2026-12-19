"""Benchmark registry: the single source of truth for every reference value and severity threshold.

Every benchmark entry declares WHAT it compares, the EXPECTED range it is compared against, the SOURCE of
that expectation and whether the expectation is an ``illustrative`` reference derived from Kshetrapal's own
synthetic generator (true for everything here today) or a real-world agronomic standard (not used until we
have a verified reference).

The registry is versioned. If any threshold changes, bump :data:`BENCHMARK_REGISTRY_VERSION` so stored
assessments can be interpreted against the registry version they were produced with.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

BENCHMARK_REGISTRY_VERSION = "2026.12.18-synthetic"

# Comparison operators, all honest about "higher is better" vs "optimal range":
# * "in_range": in_range is good; outside the range is a concern on whichever side it falls.
# * "at_least": >= threshold is good; below is a concern.
# * "at_most":  <= threshold is good; above is a concern.
# * "is_true":  a boolean must be true (for example irrigation available).
ComparisonOp = Literal["in_range", "at_least", "at_most", "is_true"]

# Severity when the observation falls outside the acceptable range. Thresholds that promote a deviation to a
# higher severity live on each benchmark (see ``escalate_at``), so severity never comes from thin air.
Severity = Literal["informational", "low", "moderate", "high", "critical"]


@dataclass(frozen=True)
class BenchmarkSource:
    """Where a benchmark comes from and whether it is illustrative."""

    id: str
    description: str
    # True while the only reference is Kshetrapal's synthetic generator; False only for verified agronomic data.
    is_illustrative: bool
    reference_period: str  # "2021-22 through 2023-24" or "5-season observation window"


# ── Sources ───────────────────────────────────────────────────────────────────

SYN_GEN_NDVI = BenchmarkSource(
    id="KSHETRAPAL_SYNTHETIC_GENERATOR_V3",
    description="Peak-NDVI and sensitivity parameters of the Kshetrapal Phase 2 synthetic crop generator "
                "(services/ai-geo-engine/app/datasets/synthetic/reference.py).",
    is_illustrative=True,
    reference_period="synthetic 5-season window used by the Phase 2 pilot dataset",
)
SYN_GEN_DISTRICT = BenchmarkSource(
    id="KSHETRAPAL_SYNTHETIC_DISTRICT_PROFILES",
    description="District-level annual rainfall, seasonal split and inter-annual variation from the "
                "DistrictProfile table in the Phase 2 generator.",
    is_illustrative=True,
    reference_period="Phase 2 synthetic agro-climatic configuration",
)
SYN_GEN_IRRIGATION = BenchmarkSource(
    id="KSHETRAPAL_SYNTHETIC_IRRIGATION_MIX",
    description="Reliability Beta(a,b) means for each irrigation type in the Phase 2 generator "
                "(IRRIGATION_RELIABILITY_BETA).",
    is_illustrative=True,
    reference_period="Phase 2 synthetic parameterisation",
)
KSHETRAPAL_CONFIG = BenchmarkSource(
    id="KSHETRAPAL_CONFIG",
    description="Kshetrapal configured operational thresholds (water availability, drought index, "
                "market-road access).",
    is_illustrative=True,
    reference_period="Kshetrapal 2026 demonstration configuration",
)


# ── Benchmarks ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Benchmark:
    """One comparison the engine knows how to carry out against an engine indicator."""

    indicator_id: str                   # stable identifier, used by the frontend
    label: str                          # human-readable
    section: str                        # section in the engine response ("seasonal_ndvi", …)
    value_key: str                      # key inside that section's "values" dict
    unit: str                           # "0-1 index", "mm", "%", "km", "share 0-1", etc.
    higher_is: Literal["better", "worse", "neutral"]
    op: ComparisonOp
    # For ``in_range`` this is the (low, high) range considered acceptable.
    # For ``at_least`` it is (threshold, None); for ``at_most`` (None, threshold); ``is_true`` (None, None).
    acceptable: tuple[float | None, float | None]
    # Escalation rule: percentage deviation from the nearer bound that promotes severity.
    # None means "never escalate past moderate".
    escalate_at: dict[Severity, float] = field(default_factory=dict)
    source: BenchmarkSource = KSHETRAPAL_CONFIG
    # Depends on crop / district / season, so adjustment hooks below may override ``acceptable`` per context.
    crop_specific: bool = False
    season_specific: bool = False
    district_specific: bool = False
    note: str = ""


# Baseline registry. ``acceptable`` for NDVI and irrigation reliability is adjusted at runtime via the
# crop-specific / district-specific hooks in :mod:`app.benchmarks.engine`, so the defaults here are the "if we
# don't know the crop" fallback.

BASE_BENCHMARKS: tuple[Benchmark, ...] = (
    # Vegetation
    Benchmark(
        indicator_id="ndvi_peak",
        label="Peak-season NDVI",
        section="seasonal_ndvi", value_key="ndvi_max_5s",
        unit="0-1 vegetation index",
        higher_is="better", op="at_least",
        acceptable=(0.55, None),
        escalate_at={"moderate": 0.10, "high": 0.25, "critical": 0.40},
        source=SYN_GEN_NDVI, crop_specific=True,
        note="Compared against the generator's peak-NDVI for the primary crop; lower peaks suggest poor canopy.",
    ),
    Benchmark(
        indicator_id="ndvi_mean",
        label="Average NDVI across the observed window",
        section="seasonal_ndvi", value_key="ndvi_mean_5s",
        unit="0-1 vegetation index",
        higher_is="better", op="at_least",
        acceptable=(0.40, None),
        escalate_at={"moderate": 0.12, "high": 0.30, "critical": 0.50},
        source=SYN_GEN_NDVI, crop_specific=True,
    ),
    Benchmark(
        indicator_id="vigour_mean",
        label="Crop vigour (NDVI vs crop peak)",
        section="crop_vegetation_health", value_key="vigour_mean_5s",
        unit="0-1 share of crop peak",
        higher_is="better", op="at_least",
        acceptable=(0.70, None),
        escalate_at={"moderate": 0.10, "high": 0.25, "critical": 0.40},
        source=SYN_GEN_NDVI, crop_specific=True,
    ),
    Benchmark(
        indicator_id="ndvi_stability",
        label="Season-to-season NDVI stability",
        section="seasonal_ndvi", value_key="ndvi_seasonal_std_5s",
        unit="standard deviation (0-1 index)",
        higher_is="worse", op="at_most",
        acceptable=(None, 0.12),
        escalate_at={"moderate": 0.25, "high": 0.60, "critical": 1.00},
        source=SYN_GEN_NDVI,
        note="Large swings across seasons indicate inconsistent cropping or recurring stress.",
    ),
    # Rainfall & drought
    Benchmark(
        indicator_id="rainfall_deviation",
        label="Seasonal rainfall vs district normal",
        section="rainfall_drought", value_key="rainfall_dev_mean_pct",
        unit="% from district normal",
        higher_is="neutral", op="in_range",
        acceptable=(-20.0, 20.0),
        escalate_at={"moderate": 0.25, "high": 0.75, "critical": 1.50},
        source=SYN_GEN_DISTRICT, district_specific=True,
        note="Both strongly below and strongly above the district normal are stressful.",
    ),
    Benchmark(
        indicator_id="drought_index_mean",
        label="Average drought index",
        section="rainfall_drought", value_key="drought_index_mean",
        unit="0 (none) to 1 (severe)",
        higher_is="worse", op="at_most",
        acceptable=(None, 0.30),
        escalate_at={"moderate": 0.33, "high": 1.00, "critical": 1.66},
        source=KSHETRAPAL_CONFIG,
    ),
    Benchmark(
        indicator_id="drought_index_max",
        label="Worst-season drought index",
        section="rainfall_drought", value_key="drought_index_max",
        unit="0 (none) to 1 (severe)",
        higher_is="worse", op="at_most",
        acceptable=(None, 0.45),
        escalate_at={"moderate": 0.22, "high": 0.66, "critical": 1.00},
        source=KSHETRAPAL_CONFIG,
    ),
    Benchmark(
        indicator_id="severe_drought_seasons",
        label="Number of severe-drought seasons",
        section="rainfall_drought", value_key="severe_drought_seasons",
        unit="seasons",
        higher_is="worse", op="at_most",
        acceptable=(None, 1),
        escalate_at={"moderate": 1.0, "high": 2.0, "critical": 3.0},  # +N seasons above threshold
        source=KSHETRAPAL_CONFIG,
    ),
    # Irrigation & water
    Benchmark(
        indicator_id="irrigation_available",
        label="Irrigation available",
        section="irrigation", value_key="irrigation_available",
        unit="boolean",
        higher_is="better", op="is_true",
        acceptable=(None, None),
        escalate_at={"high": 0.0},
        source=KSHETRAPAL_CONFIG,
        note="Non-irrigated parcels can still perform in rainfed regions but face higher drought exposure.",
    ),
    Benchmark(
        indicator_id="irrigation_reliability",
        label="Irrigation reliability (share of crop-water demand met)",
        section="irrigation", value_key="irrigation_reliability",
        unit="share 0-1",
        higher_is="better", op="at_least",
        acceptable=(0.55, None),
        escalate_at={"moderate": 0.15, "high": 0.40, "critical": 0.70},
        source=SYN_GEN_IRRIGATION,
    ),
    Benchmark(
        indicator_id="water_availability_index",
        label="Seasonal water-availability index",
        section="irrigation", value_key="water_availability_index",
        unit="0-1 index",
        higher_is="better", op="at_least",
        acceptable=(0.50, None),
        escalate_at={"moderate": 0.15, "high": 0.40, "critical": 0.70},
        source=KSHETRAPAL_CONFIG,
    ),
    Benchmark(
        indicator_id="irrigated_area_fraction",
        label="Share of parcel area under irrigation",
        section="irrigation", value_key="irrigated_area_fraction",
        unit="share 0-1",
        higher_is="better", op="at_least",
        acceptable=(0.50, None),
        escalate_at={"moderate": 0.20, "high": 0.60, "critical": 1.00},
        source=KSHETRAPAL_CONFIG,
    ),
    # Market & road access
    Benchmark(
        indicator_id="market_access_index",
        label="Market access index",
        section="market_road_access", value_key="market_access_index",
        unit="0-1 index",
        higher_is="better", op="at_least",
        acceptable=(0.40, None),
        escalate_at={"moderate": 0.25, "high": 0.60, "critical": 1.00},
        source=KSHETRAPAL_CONFIG,
    ),
    Benchmark(
        indicator_id="distance_to_market_km",
        label="Road distance to market",
        section="market_road_access", value_key="distance_to_market_km",
        unit="km",
        higher_is="worse", op="at_most",
        acceptable=(None, 15.0),
        escalate_at={"moderate": 0.33, "high": 1.00, "critical": 2.00},
        source=KSHETRAPAL_CONFIG,
    ),
    # Heat
    Benchmark(
        indicator_id="heat_stress_days",
        label="Average heat-stress days per season",
        section="temperature_heat_stress", value_key="heat_stress_days_mean",
        unit="days",
        higher_is="worse", op="at_most",
        acceptable=(None, 20),
        escalate_at={"moderate": 0.50, "high": 1.50, "critical": 3.00},
        source=KSHETRAPAL_CONFIG,
    ),
)

# Crop-specific peak-NDVI override. Lifted from CROPS[...].peak_ndvi in reference.py. Kept here so the
# registry stays self-contained and is easy to re-review. "Minimum acceptable peak" is set to 85% of the
# healthy peak NDVI, which is the convention we document in docs/11-agricultural-intelligence/.
_CROP_PEAK_NDVI = {
    "RICE": 0.80, "WHEAT": 0.78, "COTTON": 0.70, "SOYBEAN": 0.76, "MAIZE": 0.75,
    "GROUNDNUT": 0.66, "PIGEON_PEA": 0.64, "PEARL_MILLET": 0.58, "SORGHUM": 0.60,
    "MUSTARD": 0.68, "CHICKPEA": 0.60,
}
CROP_PEAK_NDVI_MIN = {k: round(v * 0.85, 3) for k, v in _CROP_PEAK_NDVI.items()}
CROP_VIGOUR_MIN = 0.70  # a crop performing at ≥ 70 % of its own peak NDVI


def crop_adjusted_ndvi_peak(crop: str | None) -> tuple[float, float] | None:
    """Acceptable peak-NDVI range for this crop, or None if we don't know the crop."""
    if not crop or crop not in CROP_PEAK_NDVI_MIN:
        return None
    lo = CROP_PEAK_NDVI_MIN[crop]
    return (lo, None)  # type: ignore[return-value]


# District-specific rainfall normal (for sanity only; we compare the deviation %, not the mm value)
_DISTRICT_RAIN_CV = {
    "LDH": 0.22, "BTI": 0.30, "KNL": 0.24, "HSR": 0.32, "MRT": 0.24, "BRY": 0.24, "PRN": 0.22,
    "PBD": 0.20, "IDR": 0.26, "VDS": 0.27, "YTL": 0.30, "ANR": 0.34, "RJT": 0.40, "MSN": 0.36,
    "SGN": 0.42, "RCR": 0.32, "BGM": 0.28, "GNT": 0.26, "ATP": 0.38, "WGL": 0.28, "TNJ": 0.26,
}


def district_rainfall_band_pct(district_code: str | None) -> tuple[float, float] | None:
    """± percentage window considered normal for the district, scaled by its inter-annual CV.

    A high-CV district (say Rajasthan) genuinely sees rainfall swing ±40 %; comparing it against a
    national ±20 % window would mis-flag normal variability as a problem.
    """
    cv = _DISTRICT_RAIN_CV.get(district_code or "")
    if cv is None:
        return None
    band = round(cv * 100, 1)  # ±1 CV in %
    return (-band, band)
