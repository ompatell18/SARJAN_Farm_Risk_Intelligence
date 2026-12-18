# 03 · Evidence-quality methodology

## What evidence quality is

Evidence quality measures how reliable the **agricultural evidence** behind the benchmark comparison is for
this particular parcel and assessment. It is **not**:

* model accuracy (ROC-AUC, F1 — see [06 · Model evaluation](06_model_experiments_and_evaluation.md)),
* the risk probability or the risk band (that comes from the `3.0.0-xgboost-f101f302` model),
* a prediction of whether the loan will perform.

The UI shows these three things in separate sections of the result page so an officer cannot conflate them.

## The six factors

| Factor | Weight | What it measures |
|---|---|---|
| `data_completeness` | 0.25 | Share of benchmarks with an observed value (not `INSUFFICIENT_DATA`). |
| `source_verification` | 0.20 | Share of benchmarks whose source is marked `is_illustrative=False`. Today every benchmark is synthetic, so this factor is `0.0` across the board and the classification is capped at `MODERATE`. |
| `observation_recency` | 0.15 | How recent the latest observed season is, relative to the assessment date. |
| `coverage_sufficient_share` | 0.15 | Share of indicator groups (NDVI, rainfall, irrigation, market access, …) that produced at least one benchmark. |
| `missing_or_estimated_values` | 0.15 | `1 - share of values flagged as `imputed` or `estimated` by the engine. |
| `available_indicator_count` | 0.10 | How broad the available indicator set is relative to the registry size. |

Weights sum to 1.0. The score is `round(100 × sum(weight_i × factor_i))`.

## Classification bands

| Score | Classification |
|---|---|
| ≥ 80 | `HIGH` |
| 60 – 79 | `MODERATE` |
| 40 – 59 | `LOW` |
| < 40 | `INSUFFICIENT` |

In addition, if more than half of the benchmarks come back `INSUFFICIENT_DATA`, the classification is forced
to `INSUFFICIENT` regardless of the numeric score.

## Why source_verification matters so much

Today **every benchmark source is synthetic** (see
[02 · Source registry](02_benchmark_source_registry.md)), so `source_verification` scores 0.0 for every
assessment. With a weight of 0.20 that means the maximum achievable score, even with perfect completeness,
recency and coverage, is `100 × 0.8 = 80`, which lands on the border of HIGH / MODERATE. The engine therefore
caps the classification at MODERATE whenever `source_verification < 0.5`, so a synthetic-only assessment is
never displayed as HIGH evidence quality by accident. This cap goes away automatically the day any
`BenchmarkSource.is_illustrative` becomes `False`.

## What the UI shows

The `EvidenceQualityPanel` component (`frontend/src/components/assessment/AgriculturalIntelligence.tsx`)
renders:

* the score out of 100 and the classification chip,
* a one-sentence explanation (from the engine),
* a factor table (each factor's 0 – 1 score and its weight percentage),
* a bottom note repeating that evidence quality is separate from model accuracy and from the risk
  probability.

## Testing

The `_evidence_quality` unit tests in `services/ai-geo-engine/tests/test_benchmarks.py` cover:

* Factor weights sum to 1.
* Synthetic-only input caps `source_verification` at 0 and caps classification at `MODERATE`.
* A majority-INSUFFICIENT scenario forces `INSUFFICIENT` regardless of score.
* Recency scoring: 2024-latest vs 2017-latest.
* The frontend test
  [`AgriculturalIntelligence.test.tsx`](../../frontend/src/components/assessment/__tests__/AgriculturalIntelligence.test.tsx)
  checks the panel's score, classification and factor rows render.
