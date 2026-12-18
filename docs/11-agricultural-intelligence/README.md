# 11 · Agricultural Intelligence (SARJAN 2.0)

This set documents the SARJAN 2.0 enhancement built on top of Phases 1 – 10:

| # | Document | What it covers |
|---|----------|----------------|
| 00 | [Inspection & plan](00_inspection_and_plan.md) | Pre-work inspection of the running system and the plan actually executed |
| 01 | [Benchmark methodology](01_benchmark_methodology.md) | The benchmark registry, classification rules, severity ladder, synthetic-vs-authoritative boundary |
| 02 | [Benchmark source registry](02_benchmark_source_registry.md) | The four `BenchmarkSource` entries and every benchmark rule they back |
| 03 | [Evidence quality methodology](03_evidence_quality_methodology.md) | The six factors, their weights, classification thresholds, and what evidence quality is not |
| 04 | [Red-flag rules](04_red_flag_rules.md) | How a benchmark becomes a red flag, severity order, follow-up actions, missing-data handling |
| 05 | [Farm health map](05_farm_health_map.md) | Parcel-level choropleth design, why this is not a pixel heatmap, per-season strip |
| 06 | [Model experiments & evaluation](06_model_experiments_and_evaluation.md) | SARJAN 2.0 model workstream, including the honest report against the 0.75 – 0.80 target |
| 07 | [Data provenance](07_data_provenance.md) | How every observation and benchmark is tagged with its source and whether it is synthetic |
| 08 | [Known limitations](08_known_limitations.md) | What the enhancement does *not* do, and where to be careful |
| 09 | [Final report](09_final_report.md) | The 13-point delivery report with files, examples, metrics and screenshots |

## One-paragraph summary

SARJAN 2.0 adds four analyst-facing blocks on top of the engine's existing indicators, risk score and SHAP:
a **benchmark comparison** between observed values and typed, versioned references; **YES / NO / INSUFFICIENT
EVIDENCE** findings with reasons; an **evidence-quality** score that measures how reliable the comparison is
(separate from model accuracy and from the risk probability); and an **agricultural red-flag** list that sorts
only the moderate / high / critical deviations, with recommended follow-up. Every benchmark carries an
explicit `source` and `is_illustrative` flag — so synthetic benchmarks are never passed off as agronomic
standards. The result page is redesigned as a 13-section dashboard and adds an **interactive farm health map**
that colours the real parcel polygon per indicator (and a per-season NDVI strip), with an explicit notice that
this is parcel-level colouring, not a pixel raster.

## Boundaries that stayed intact

* No change to Keycloak or the H1 least-privilege Postgres runtime role.
* No change to the Java core-api endpoints; the engine response grew two **additive** keys
  (`agricultural_intelligence`, `benchmark_registry_version`) that the backend passes through unchanged.
* The deployed model artifact (`3.0.0-xgboost-f101f302`) was not retrained or overwritten. The SARJAN 2.0
  model workstream is **reporting-only**.
* No external paid APIs, no satellite feeds, no new standards invented.
* YES / NO findings describe agricultural evidence only; they are not loan approvals or rejections, and the
  disclaimer is echoed on the result page.
