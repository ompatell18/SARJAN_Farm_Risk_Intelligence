# Data Provenance and Limitations (Kshetrapal Phase 4)

## 1. What is real and what is synthetic today

| Data | Current source in this deployment | Real-data capability implemented |
|---|---|---|
| Parcel boundary | Synthetic Phase 2 rectangles, or a WKT supplied in the request | **Yes.** Any valid polygon in any EPSG CRS |
| Area, perimeter, centroid | **Calculated** (geodesic and UTM) from the boundary | Yes |
| NDVI | Synthetic NDVI proxy records (simulated acquisitions) | **Yes.** Local NDVI GeoTIFFs plus `catalog.json`. Tested only on fixture rasters; **no satellite imagery processed** |
| Crop history | Synthetic records, or supplied | Supplied records only |
| Weather and drought | Synthetic records, or supplied | Calculation functions plus provider interface; **no observed weather source integrated** |
| Irrigation | Synthetic records, or supplied | Validation and formula; **no verified irrigation registry** |
| Market access | Synthetic records, or supplied | **Yes.** Local GeoJSON markets and roads (geodesic distances). **No real market or road data bundled** |
| Soil type, loan terms | Synthetic, or supplied | Supplied values |

**Sentinel-2:** not integrated. The architecture accepts Sentinel-2-derived NDVI GeoTIFFs prepared outside Kshetrapal, but none have been processed. No response claims satellite observation unless a raster catalog declaring `is_synthetic: false` is configured and used. Even then the label is `real_declared`, meaning Kshetrapal has not independently verified the origin.

## 2. Provenance fields (on every indicator group, geometry, soil and loan terms)

| Field | Values |
|---|---|
| `source_id` | e.g. `kshetrapal_phase2_synthetic:pilot`, `ndvi_raster_catalog:<name>`, `vector_access:<layers>`, `request_payload` |
| `source_type` | `synthetic`, `real_declared` (declared real by its catalog or metadata), `user_supplied` (origin unknown) |
| `is_synthetic` | `true`, `false`, or `null` (unknown, supplied in the request) |
| `method` | `calculated`, `recorded`, `supplied`, `calculated_from_recorded`, `calculated_from_supplied` |
| `observation_period` | The five history seasons (Kharif 2021 to Kharif 2023), the acquisition date range for rasters, or "static at prediction point" / "synthetic record (no observation date)" |
| `coverage_sufficient`, `coverage` | Per-season status and valid/scheduled acquisitions; for rasters, pixel counts and coverage per acquisition (under `details.raster_acquisitions`) |
| `imputed`, `imputed_items`, `imputation_method` | Which seasonal values were imputed and how |
| `notes` | Plain statements, e.g. "Synthetic proxy values … NOT satellite, weather-station, irrigation-survey or road-network observations" |

The top-level `data_quality` and `sources` summarise every source used, so a reader never has to infer whether synthetic data was involved.

## 3. Imputation policy

- **Real or supplied data:** never imputed. Missing seasons or insufficient coverage make the affected features unavailable, and the model input is not produced.
- **Synthetic Phase 2 data:** the provider applies Phase 2's own hierarchical median imputation, inside the synthetic dataset only, so that synthetic parcels reproduce the training features. This covers 14 NDVI parcel-seasons and 252 rainfall parcel-seasons in the pilot; 260 parcels have at least one imputed value. Each value is flagged.
- **No cross-source substitution:** synthetic values are never used to fill a gap in a configured real source.

## 4. Integrity safeguards

- The synthetic dataset loads only if `manifest.json` has `synthetic: true` and every raw table matches its SHA-256.
- Raster catalogs and vector layers must declare `is_synthetic`; files are confined to their folder; outcome-season acquisitions are rejected.
- Request season lists must be exactly the five history seasons; the financed season (Rabi 2023-24) is rejected.
- Outcome columns (days past due, restructuring, target) are never loaded by the indicator engine.
- The Phase 3 model and its artifacts are read-only; Phase 4 does not retrain or modify them.

## 5. Limitations

1. **Synthetic dependence.** Model-ready indicators currently come from synthetic data or unverified supplied values. They describe the Phase 2 simulator, not real farms.
2. **No satellite processing.** The NDVI raster path is validated on fixtures only. Cloud masking, compositing, atmospheric correction and sensor harmonisation must happen before the GeoTIFFs reach Kshetrapal.
3. **Straight-line market distance.** Vector-layer distances under-state the road distance the model was trained on.
4. **Area basis.** The geodesic area is 0.46% below the synthetic `farm_area_ha`. Since Phase 5, provider parcels compute `loan_amount_per_ha` from the recorded `farm_area_ha` (exactly as in training); caller-supplied boundaries use their geodesic area, which may differ from a lender's recorded area.
5. **Regional drought index.** It is district-level by design, so it does not distinguish parcels within a district.
6. **Phase 2 parameters.** The crop reference peaks, irrigation erosion factors and road-type scores are modelling assumptions.
7. **Persistence.** Calculated results are cached in process memory only.
8. **Model performance (post-retrain).** The Phase 3 model has been re-tuned with an expanded hyper-parameter grid (district-grouped CV on training districts only). The headline KPI is the **mean test ROC-AUC across 10 district-held-out splits = 0.800** (σ 0.037, range 0.74–0.86), which clears the ≥ 0.75 target. The fixed-seed split is 0.751; validation 0.823. Nothing was tuned on test data. See `model_evaluation_report.md`. Real-data external validity still cannot be assessed until labelled real outcomes exist.
