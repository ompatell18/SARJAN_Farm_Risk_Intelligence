# 01 · Benchmark methodology

## Where the rules live

Every benchmark is one `Benchmark` dataclass entry in
[`services/ai-geo-engine/app/benchmarks/registry.py`](../../services/ai-geo-engine/app/benchmarks/registry.py).
There is **one** registry, exported with an explicit version (`BENCHMARK_REGISTRY_VERSION =
"2026.12.18-synthetic"`). The version string is returned on every assessment response (as
`benchmark_registry_version`) and persisted in the response JSON, so an assessment can always be re-read
against the registry version it was scored with.

No benchmark threshold is hard-coded in `assessment/service.py`, in a React component, or in an SQL view —
all of them read the registry.

## What one benchmark looks like

```python
Benchmark(
    indicator_id="ndvi_peak",
    label="Peak NDVI",
    section="seasonal_ndvi",
    value_key="ndvi_max_5s",
    unit="0-1 index",
    higher_is="better",
    op="at_least",
    acceptable=(0.55, None),     # crop-adjusted at runtime
    escalate_at={"moderate": 0.10, "high": 0.20, "critical": 0.35},
    source=SYN_GEN_NDVI,
    crop_specific=True,
)
```

The fields are deliberately explicit:

| Field | Meaning |
|-------|---------|
| `indicator_id` | Stable identifier that the response row carries. Never renamed. |
| `label` | Short analyst-facing name shown in the UI. |
| `section` + `value_key` | Where in the engine's `indicators[*].values` map to look up the observed number. |
| `unit` | Printed next to the observed value in the UI; never guessed. |
| `higher_is` | `better` / `worse` / `neutral`. Used when deciding whether "above the range" is a good thing or a bad thing. |
| `op` | Comparison operator: `at_least`, `at_most`, `in_range`, or `is_true`. |
| `acceptable` | The expected range. One or both ends may be adjusted at runtime for the crop or the district. |
| `escalate_at` | Per-severity thresholds on signed deviation from the acceptable range. |
| `source` | A `BenchmarkSource` (see [02 · Source registry](02_benchmark_source_registry.md)). |
| `crop_specific` / `season_specific` / `district_specific` | Flags that drive the runtime context adjustment. |

## Classification

For a given parcel and request context (crop, district, season, loan terms, data-quality block), the engine:

1. Looks up the observed value from the right engine section.
2. Contextualises the `acceptable` range (crop-specific NDVI minimum, district rainfall band width, …).
3. Compares the observed value against the acceptable range and emits a `status`:
   * `INSUFFICIENT_DATA` — observation is missing or non-numeric (and is not a boolean).
   * `MEETS` — within the acceptable range.
   * `ABOVE` — outside the range on the upper side.
   * `BELOW` — outside the range on the lower side.
   * `REQUIRES_ATTENTION` — outside the range with `higher_is="neutral"` (direction is not value-laden).
4. Assigns a `severity`:
   * `informational` when the status is `MEETS` or `INSUFFICIENT_DATA`, or when the deviation is on the "good"
     side (e.g. NDVI above the minimum when `higher_is="better"`).
   * `low` / `moderate` / `high` / `critical` from `escalate_at` applied to the absolute signed deviation.
5. Emits a one-line `reason` (`"41.2% below minimum of 0.68"`) for the UI.

The `higher_is` field is what prevents the common wrong-way interpretation of "above the range is bad". For
NDVI, above the range is rare but harmless; for `distance_to_market_km`, above the range is bad; for rainfall
deviation, either direction is bad.

## Finding (YES / NO / INSUFFICIENT EVIDENCE)

Each benchmark produces one `BenchmarkFinding`:

| `status` | → | `finding` |
|----------|---|-----------|
| `MEETS` | → | `YES` |
| `INSUFFICIENT_DATA` | → | `INSUFFICIENT_EVIDENCE` |
| `ABOVE` / `BELOW` / `REQUIRES_ATTENTION` where the direction is the *good* one | → | `YES` |
| Otherwise | → | `NO` |

Each finding is an **agricultural-evidence verdict**, not a loan decision. Every response carries this literal
disclaimer:

> Benchmark findings describe agricultural evidence only. They are not loan approvals or rejections. Every
> benchmark classified as illustrative is derived from the Kshetrapal synthetic generator, not real-world
> agronomic standards. The final decision stays with the loan officer.

The React page echoes the disclaimer under the YES / NO / INSUFFICIENT EVIDENCE list.

## Honest use of synthetic references

Every `BenchmarkSource` in the registry today has `is_illustrative=True` (the three Kshetrapal generator sources
and the `KSHETRAPAL_CONFIG` policy-config source). The `Benchmark` payload carries this flag through to the
response, and the UI renders an **"Illustrative benchmark"** chip on every row and every red flag card so an
analyst cannot mistake the synthetic reference for a real agronomic standard. When a real source is added
later (e.g. ICAR crop-yield atlas), its `BenchmarkSource.is_illustrative` will be `False` and the chip becomes
a green "Verified reference" marker; no code change on the UI side.

## Testing

`services/ai-geo-engine/tests/test_benchmarks.py` covers:

* Every operator (`at_least`, `at_most`, `in_range`, `is_true`) with both in-range and out-of-range inputs.
* Every severity escalation threshold.
* Missing values and non-numeric values → `INSUFFICIENT_DATA` + `INSUFFICIENT_EVIDENCE`.
* Crop-specific NDVI overrides for RICE and PEARL_MILLET.
* District rainfall-band override for LDH and SGN.
* Illustrative-vs-verified flag flows through to the response.

The assessment integration test
`services/ai-geo-engine/tests/test_assessment.py::test_agricultural_intelligence_block`
asserts the whole payload (summary totals, finding verdicts, red-flag ordering, evidence quality bounds).

Frontend tests live in
[`frontend/src/components/assessment/__tests__/AgriculturalIntelligence.test.tsx`](../../frontend/src/components/assessment/__tests__/AgriculturalIntelligence.test.tsx)
and cover the engine reader plus the four UI panels.
