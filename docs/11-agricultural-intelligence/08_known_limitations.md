# 08 · Known limitations

The enhancement is deliberate about what it does **not** do. These are the limitations an officer, reviewer
or jury needs to see before relying on the output:

## Data

* Every benchmark source is **synthetic** today
  ([02 · Source registry](02_benchmark_source_registry.md)). The UI marks every row as
  `Illustrative benchmark`; the officer must not read the YES / NO verdicts as agronomic truth.
* NDVI is a **synthetic proxy** from the Phase 2 generator. No Sentinel-2 raster is used.
* No per-pixel data exists, so the Farm Health Map is a **parcel-level choropleth**, not a pixel heatmap.
* Rainfall deviation is a **generator proxy**, not IMD observations.
* The target label (`target_high_risk`) is a **proxy outcome** from the synthetic generator, not real-world
  loan delinquency.

## Model

* Deployed model AUC on the untouched district test split is **0.7032**; the observable-feature ceiling on
  that split is **0.7446**. The SARJAN 2.0 target of 0.75 – 0.80 is **not** reached honestly on this split.
  See [06 · Model evaluation](06_model_experiments_and_evaluation.md).
* Random-split AUC (~0.77) is reported as additional context but is **not** the primary metric because random
  folds leak district-level signal.
* Class weighting hurt test AUC and was rejected.
* The sensitivity-split mean (0.736 ± 0.038) is in / near the target band on some district splits, but we
  continue to report the frozen split's number.

## Evidence quality

* Because every source is synthetic, `source_verification = 0.0` across every assessment today, so evidence
  quality is capped at MODERATE. That cap goes away automatically the moment any `BenchmarkSource` becomes
  verified.
* Recency factor assumes one observation per season and uses the latest season's year; it is not sensitive to
  within-season timing.

## Red flags

* Missing data is **never** a red flag. Officers who are used to "no NDVI → suspicious" flows need to look
  at Evidence Quality as well as Red Flags.
* The follow-up text for each indicator is a short, deterministic suggestion; it is not a procedural SOP.

## Decision

* YES / NO / INSUFFICIENT EVIDENCE verdicts describe **agricultural evidence only**. They are **not** loan
  approvals or rejections, and the system does not auto-approve or auto-reject. The officer's decision is
  recorded separately (Phase 7 officer-decision flow) and overrides the model.

## Scope

* No new standards were invented (ICAR / NRSC / IMD / state-ag references are future work).
* No paid APIs were integrated.
* The Java core-api endpoints were **not** modified; the engine response grew two additive keys only.
* Keycloak authentication and the H1 Postgres runtime role were not changed.
