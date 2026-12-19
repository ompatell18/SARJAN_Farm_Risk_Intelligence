# 02 · Benchmark source registry

Every benchmark is tagged with a `BenchmarkSource`. The source describes **where the expected range came
from**, and whether it is an authoritative agronomic standard or a synthetic reference.

## Sources (as of `BENCHMARK_REGISTRY_VERSION = 2026.12.18-synthetic`)

| Source `id` | Description | Reference period | `is_illustrative` |
|---|---|---|---|
| `KSHETRAPAL_SYNTHETIC_GENERATOR_V3_NDVI` | NDVI expectation band derived from the Phase 2 synthetic generator's crop profiles (CropProfile peak × 0.85 as the per-crop minimum). | Phase 2 synthetic dataset, 2026-12-18 | ✅ |
| `KSHETRAPAL_SYNTHETIC_GENERATOR_V3_DISTRICT` | District rainfall-CV bands from the synthetic DistrictProfile. | Phase 2 synthetic dataset, 2026-12-18 | ✅ |
| `KSHETRAPAL_SYNTHETIC_GENERATOR_V3_IRRIGATION` | Expected irrigation reliability from IRRIGATION_RELIABILITY_BETA (per irrigation type). | Phase 2 synthetic dataset, 2026-12-18 | ✅ |
| `KSHETRAPAL_CONFIG` | Kshetrapal policy configuration (drought caps, market-access floors, loan-terms limits). | Kshetrapal platform configuration, 2026-12 | ✅ |

All four are explicitly marked `is_illustrative=True`. When an authoritative source is added later (ICAR,
NRSC, IMD, state agriculture department), a new `BenchmarkSource` is added with `is_illustrative=False`; the
UI then renders a green "Verified reference" chip instead of the amber "Illustrative benchmark" chip.

## Which benchmarks are on which source?

| Benchmark (`indicator_id`) | Operator | Source |
|---|---|---|
| `ndvi_peak` | `at_least` (crop-adjusted min) | KSHETRAPAL_SYNTHETIC_GENERATOR_V3_NDVI |
| `ndvi_mean` | `at_least` | KSHETRAPAL_SYNTHETIC_GENERATOR_V3_NDVI |
| `vigour_mean` | `at_least` | KSHETRAPAL_SYNTHETIC_GENERATOR_V3_NDVI |
| `ndvi_stability` | `at_most` | KSHETRAPAL_SYNTHETIC_GENERATOR_V3_NDVI |
| `rainfall_deviation` | `in_range` (district-adjusted) | KSHETRAPAL_SYNTHETIC_GENERATOR_V3_DISTRICT |
| `drought_index_mean` | `at_most` | KSHETRAPAL_CONFIG |
| `drought_index_max` | `at_most` | KSHETRAPAL_CONFIG |
| `severe_drought_seasons` | `at_most` | KSHETRAPAL_CONFIG |
| `irrigation_available` | `is_true` | KSHETRAPAL_CONFIG |
| `irrigation_reliability` | `at_least` | KSHETRAPAL_SYNTHETIC_GENERATOR_V3_IRRIGATION |
| `water_availability_index` | `at_least` | KSHETRAPAL_SYNTHETIC_GENERATOR_V3_IRRIGATION |
| `irrigated_area_fraction` | `at_least` | KSHETRAPAL_SYNTHETIC_GENERATOR_V3_IRRIGATION |
| `market_access_index` | `at_least` | KSHETRAPAL_CONFIG |
| `distance_to_market_km` | `at_most` | KSHETRAPAL_CONFIG |
| `heat_stress_days` | `at_most` | KSHETRAPAL_CONFIG |

Changes to this table bump `BENCHMARK_REGISTRY_VERSION`.

## Contextualisation

* **Crop-specific NDVI**: `crop_adjusted_ndvi_peak(crop)` returns `CropProfile.peak × 0.85`. RICE → 0.68,
  PEARL_MILLET → 0.493, and so on.
* **District rainfall band**: `district_rainfall_band_pct(district_code)` returns ±CV% for the district. LDH
  (low CV) → ±22 %; SGN (high CV) → ±42 %. The `in_range` operator is applied around 0 %.
* **Season**: Benchmarks that depend on growth stage set `season_specific=True`; today only the NDVI ones use
  it, with the season taken from the Phase 2 history (five observed seasons; the comparison crop is pulled
  from the loan terms).
