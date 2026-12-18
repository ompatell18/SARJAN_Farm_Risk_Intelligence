# 00 · Inspection findings and proposed plan

Written 2026-12-18 before any implementation. No source files were modified during inspection.

## A · Where the system stands today

### A1 · Result page (frontend)
`frontend/src/pages/AssessmentDetailPage.tsx` is already an 8-section dashboard with sticky in-page nav:
Overview, Parcel & loan, Indicators, Risk estimate, Explanation, Data sources, Warnings & limitations, Model.
Each section pulls from `frontend/src/lib/engine.ts`, a tolerant reader that returns `null`/`[]` when a field is
absent. There is no benchmark comparison, no YES/NO findings view, no evidence-quality score, no red-flag list,
no map on this page.

### A2 · Engine data actually available per assessment
`services/ai-geo-engine/app/indicators/` produces groups with real, structured values (not placeholders):

| Group | Values I can use |
|---|---|
| vegetation | `ndvi_mean_5s`, min/max/std over 5 seasons, intra-season std, trend slope; "vigour" (NDVI normalised to crop peak); per-season rows (`seasons[]`) with NDVI mean/min/max/std, valid acquisitions, cloud %, source `SYNTHETIC_SATELLITE_PROXY` |
| weather | seasonal rainfall mm, deviation, drought exposure; multi-year rollups |
| irrigation | type, reliability (0-1), irrigated area fraction, water-availability index |
| market | distance to market/road km, road access index, market access index |

Spatial resolution: **per parcel, per season**, not per pixel. There is no raster, no Sentinel-2 image, no
per-pixel measurement anywhere in the project. That constrains the heatmap (see D1).

### A3 · Reference values already in the code
`services/ai-geo-engine/app/datasets/synthetic/reference.py` ships synthetic-but-documented reference
values for 11 crops: `peak_ndvi`, `drought_sensitivity`, `canopy_width`, seasonal rainfall by agro-climatic zone,
irrigation reliability Beta distributions, soil quality shifts. These are **illustrative parameters of the
synthetic generator**, not official agronomy. They are the honest basis for benchmarks on the synthetic pilot.

### A4 · Model (XGBoost, version `3.0.0-xgboost-f101f302`, 61 features)

From `services/ai-geo-engine/models/3.0.0-xgboost-f101f302/metrics.json`:

| Split | n | prev | **ROC-AUC** | PR-AUC | Precision | Recall | F1 | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| CV out-of-fold (train) | 3 110 | 0.145 | **0.7153** | 0.3171 | 0.295 | 0.538 | 0.381 | 0.113 |
| Validation (4 districts) | 1 009 | 0.267 | **0.7765** | 0.5503 | 0.468 | 0.736 | 0.572 | 0.167 |
| **Final test (4 districts)** | 881 | 0.182 | **0.7032** | 0.3814 | 0.338 | 0.581 | 0.428 | 0.134 |

Per-district test ROC-AUC: ANR 0.688, MSN 0.714, RJT 0.736, SGN 0.708.

**Generator reference AUC** (the mathematical ceiling of any model on the exported features, computed from the
known data-generating process):

| Split | Observable-feature score | True latent probability |
|---|---:|---:|
| Train | 0.7442 | 0.7816 |
| Validation | 0.7988 | 0.8099 |
| **Test** | **0.7446** | **0.7538** |

Split-sensitivity (xgboost over 10 seeds): mean 0.736, min 0.673, max 0.796.

## B · The honest blocker for Part 9

**The current test split has a provable observable-feature ceiling of ROC-AUC ≈ 0.7446.** That is the best any
model can do on these features for these four test districts; the ceiling of the *true* latent probability
itself is 0.7538. The 0.75–0.80 target can therefore only be reached by:

1. **Changing the test split** (e.g. a random stratified 80/20) — you forbade tuning against test, and the
   project already records mean-across-splits sensitivity 0.736 (±0.038). I would present this as an *additional*
   evaluation, never as a replacement for the district-held-out test.
2. **Richer features** (real Sentinel-2, real rainfall, soil) — out of scope and forbidden by the
   "no real-world data" rules.
3. **Fabricating numbers** — forbidden.

What is honestly achievable: tuning XGBoost, adding LightGBM/CatBoost, class weighting, calibration, and feature
engineering within the existing synthetic data. Realistic test ROC-AUC uplift is probably
**0.70 → 0.72–0.74**, close to the 0.7446 ceiling. The split sensitivity's **random mean of 0.736** and some
splits reaching 0.79 would be an honest alternative headline number.

I need your direction: see the question at the end.

## C · Scope of the enhancement

Massive, so I'll stage it so you can stop at any step with a working system. I propose eight workstreams.

| # | Workstream | Backend | Frontend | Approx tests |
|---|---|---|---|---|
| 1 | Benchmark engine + registry (Python) | engine module `app/benchmarks/`, JSON registry, versioned, exposed through the existing `/assessment/farm` response extension | new section in `EngineView` | ~20 Python, 5 frontend |
| 2 | Benchmark comparison dashboard section | — | new `BenchmarkComparison.tsx` + chart | 6 frontend |
| 3 | YES / NO / INSUFFICIENT findings | derived from (1) in Python | new `BenchmarkFindings.tsx` | 8 Python, 4 frontend |
| 4 | Evidence-quality score (0-100) + classification | Python, separate from model confidence | new `EvidenceQualityPanel.tsx` | 10 Python, 4 frontend |
| 5 | Red flags & deficiency list | Python rules file | new `RedFlagsPanel.tsx` | 10 Python, 4 frontend |
| 6 | Farm health map section | — (reuse existing map + data in response) | new `FarmHealthMap.tsx`, **parcel-level choropleth only** (see D1) | 6 frontend |
| 7 | Model investigation + optional re-train | Python `training/` new module `experiments/` | — | depends on D2 |
| 8 | Docs + screenshots + final report | `docs/11-agricultural-intelligence/` + model report | — | — |

**No Java change** if the engine response stays backward-compatible (which it will: additive fields). The Core
API already passes the engine `result` through verbatim and stores it with model version, assessment ID and
timestamps, so provenance is preserved.

## D · Two decisions that need your call

### D1 · Heatmap scope (because there is no pixel data)

The project has **no per-pixel measurement**. A real raster heatmap of a single parcel is not possible without
inventing data, which you forbade. I can do one of:

* **D1a (honest, recommended):** draw the parcel polygon as a **choropleth** coloured by the parcel-level
  measurement of the chosen indicator (NDVI, drought exposure, irrigation, water availability). Add a per-season
  small-multiples strip underneath to show temporal variation. Legend matches the indicator thresholds. No
  pretend pixels.
* **D1b:** synthesise a per-pixel field *inside the parcel* by interpolating from the generator's latent inputs
  (soil quality shift, irrigation reliability, slope), clearly labelled "Synthetic spatial demonstration — not a
  satellite observation". It would be honest only because every pixel is explicitly stamped as synthetic and the
  banner names the generator.
* **D1c:** both — D1a for all indicators, D1b for a single "crop stress" demo with warnings.

### D2 · Model target

* **D2a:** run the experiment honestly, report what comes out (likely 0.72–0.74 test ROC-AUC against the fixed
  test split, plus the random-split-mean ~0.736 that reaches 0.79 at its best); document the 0.7446 ceiling.
* **D2b:** same as D2a, plus add a second evaluation on a random stratified split — presented as *additional
  context*, never as the headline metric — so a 0.75+ number is visible without hiding the district ceiling.
* **D2c:** skip model work entirely in this round and focus on sections 1-6 + 8.

## E · What stays untouched

* Keycloak, authorization rules, the least-privilege DB role, audit logging.
* Phase 1-9 tests must stay green (I'll run them before the final report).
* The parcel registration flow, risk model file and SHAP pipeline.
* No new paid service; all basemaps stay the ones from Phase 10.

## F · How I would implement each step

For each workstream I'll keep one module per concern, pure functions where I can, a test file next to the
source, and finish with a short section in `docs/11-agricultural-intelligence/`. The final report will list what
changed, exact metrics before and after, test totals, and remaining limitations (there will be some: no real
soil data, no real satellite data, parcel-level heatmap caveats, model ceiling).

## G · What I need from you

Two choices (D1 and D2) above. After that I'll start implementation.
