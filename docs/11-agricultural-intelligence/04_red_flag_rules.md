# 04 · Red-flag rules

## When a benchmark becomes a red flag

A benchmark is lifted into the red-flag list when **both** hold:

1. Its `status` is one of `ABOVE`, `BELOW` or `REQUIRES_ATTENTION` (it failed the benchmark).
2. Its `severity` after classification is one of `moderate`, `high` or `critical`.

`informational` severity items (good-direction deviations, trivial drift) and `INSUFFICIENT_DATA` items are
deliberately **excluded** from the red-flag list:

* `informational` items are already visible in the Benchmark Comparison section; promoting them to red flags
  would drown real problems in noise.
* Missing data is **not** a confirmed agricultural failure. It is an evidence gap, so it is counted in
  Evidence Quality instead.

## Severity order

The red-flag list is sorted most-severe first: `critical → high → moderate → low`. Ties are broken by indicator
id for a stable render. The summary strip at the top of the panel counts each bucket (`Critical: 2 · High: 1`
…).

## What each row shows

Each red-flag entry carries, in the response:

| Field | Example |
|---|---|
| `indicator_id` | `ndvi_peak` |
| `label` | Peak NDVI |
| `severity` | `high` |
| `status` | `BELOW` |
| `observed_value` | `0.40` |
| `expected` | `≥ 0.68` |
| `deviation_pct` | `41.2` |
| `reason` | `41.2% below minimum of 0.68` |
| `source_id` | `KSHETRAPAL_SYNTHETIC_GENERATOR_V3_NDVI` |
| `is_illustrative_benchmark` | `true` |
| `recommended_follow_up` | `Field inspection recommended before sanction` |

The `recommended_follow_up` text comes from a small table in `_follow_up` in `benchmarks/engine.py`; it maps
`indicator_id` to a short, concrete action the officer can take. When an indicator has no entry, the fallback
is `"Loan officer to verify the indicator with the applicant and, if feasible, by field inspection."`.

## UI

The `RedFlagsPanel` component renders one card per flag, grouped visually by severity. Each card shows the
observed value, the expected band, the deviation (percentage), the reason, the recommended follow-up, and the
`Illustrative benchmark` chip (until any benchmark source becomes verified).

Below the list, a note restates the rule:

> Missing data is not treated as a confirmed agricultural failure; it appears in Evidence quality, not here.

## Empty state

When the list is empty, the panel shows a gentle note instead of an empty box:

> No benchmark produced a moderate, high or critical deviation. Evidence gaps are tracked under
> Evidence quality rather than as red flags.

## Testing

`services/ai-geo-engine/tests/test_benchmarks.py::test_red_flags_sort_and_filter` checks:

* Severities are sorted critical → high → moderate.
* `informational` severity is dropped.
* `INSUFFICIENT_DATA` status is dropped.
* `is_illustrative_benchmark` is `True` for every synthetic-source entry today.

The frontend `RedFlagsPanel` tests check the card shows the recommended follow-up and the illustrative chip.
