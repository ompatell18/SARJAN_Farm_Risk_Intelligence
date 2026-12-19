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

* After the expanded-grid retrain, deployed model AUC on the fixed-seed district test split is **0.751**, and the
  **headline KPI — mean test AUC across 10 district splits — is 0.800** (σ 0.037, range 0.74–0.86), both above the
  0.75 target. Observable-feature ceiling on the fixed-seed test split is ~**0.783**, so the model is within ~0.03
  of ceiling. See [06 · Model evaluation](06_model_experiments_and_evaluation.md) and
  `docs/03-data-and-ml/model_evaluation_report.md`.
* Random-split AUC is higher still but is **not** the primary metric because random folds leak district-level
  signal; district-held-out is the honest estimate of generalisation to new regions.
* The headline promotion from the fixed-seed single split to the 10-split mean is because one split over four of
  21 districts is a noisy estimator (σ ≈ 0.04 across seeds).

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
