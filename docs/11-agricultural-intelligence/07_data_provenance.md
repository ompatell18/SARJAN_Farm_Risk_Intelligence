# 07 · Data provenance

## Principle

> Never silently replace missing real observations with synthetic values.

Every indicator surfaced by the Kshetrapal pipeline carries a trace from the raw observation (synthetic or
otherwise) up to the UI card an officer reads. A missing value stays missing: it is rendered as *Not
reported* and never imputed invisibly.

## Three provenance layers

### Observation-level (engine-wide, unchanged from Phases 2 and 3)

Each `indicators[*].seasons[]` entry already carries:

* `imputed` — `True` if the engine filled this season from neighbour seasons or from a prior.
* `source` — e.g. `synthetic_generator_v3`.
* `cloud_masked_pct`, `observation_days` — for NDVI, so the analyst knows how confident the engine was.

The Farm Health Map's per-season strip surfaces these as "Imputed by the engine" or "N % cloud-masked"
labels so a season tinted from an imputed value cannot be mistaken for an observation.

### Benchmark-level (new in Kshetrapal)

Every `BenchmarkRow` returned to the UI carries:

* `source.id` — a stable identifier.
* `source.description` — a short sentence.
* `source.reference_period` — e.g. "Phase 2 synthetic dataset, 2026-12-18" or "Kshetrapal platform configuration,
  2026-12".
* `source.is_illustrative` — `True` while the source is synthetic; `False` once a verified agronomic standard
  is wired in.

The React table shows the source id and a chip. Illustrative sources render an amber "Illustrative
benchmark" chip; verified sources would render a green "Verified reference" chip. The ambiguity vanishes on
the page: an analyst can see at a glance that today every benchmark is illustrative.

### Response-level

Every assessment response carries:

* `benchmark_registry_version` — the exact registry version the comparison used.
* `agricultural_intelligence.registry_version` — the same value inside the nested block.
* `agricultural_intelligence.disclaimer` — the mandatory disclaimer that findings are evidence only, not
  loan decisions.

The response is stored by the Java core-api in its existing assessment table (as JSONB, unchanged). An
auditor can re-fetch the assessment later and trace every benchmark back to the registry version that scored
it, even after the registry is updated.

## Audit integration

The Kshetrapal enhancement does not add new audit events; it does not need to. The existing
`AuditLogWriter` records the full assessment request and response. Because the new keys are additive and
Pydantic-schema-backed, they are captured automatically.
