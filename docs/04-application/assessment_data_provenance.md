# Assessment Data Provenance (Kshetrapal Phase 5)

> Every assessment states where each number came from. **Synthetic data is never presented as real**, and a missing real measurement is never filled with a synthetic value. No real Sentinel-2, weather, irrigation, market or road data is integrated today.

## 1. Where provenance appears

| Response part | Content |
|---|---|
| `data_provenance.indicator_groups.<section>` | One entry for each of the six indicator sections (below) |
| `data_provenance.parcel_geometry`, `.soil_type` | Source of the boundary and soil class |
| `loan_terms.provenance` | Always `user_supplied`. The caller proposes the terms |
| `data_provenance.summary` | Phase 4 `data_quality`: `uses_synthetic_data`, `uses_real_declared_data`, `uses_unverified_supplied_data`, imputed values, insufficient coverage |
| `data_provenance.sources` | Every distinct source used |
| `disclaimers.this_assessment` | A plain sentence when synthetic or unverified data was used |

## 2. Per-section fields

The six sections and the Phase 4 indicator group each one draws on:

| Section | Phase 4 group |
|---|---|
| `crop_vegetation_health` | vegetation |
| `seasonal_ndvi` | vegetation |
| `irrigation` | irrigation |
| `rainfall_drought` | weather_drought |
| `temperature_heat_stress` | weather_drought |
| `market_road_access` | market_access |

Each section entry has these fields:

| Field | Meaning |
|---|---|
| `source` | e.g. `kshetrapal_phase2_synthetic:pilot`, `request_payload`, `ndvi_raster_catalog:<name>`, `vector_access:<layers>` |
| `source_type` / `is_synthetic` | `synthetic` / `true`; `user_supplied` / `null` (unknown); `real_declared` / `false` (declared real by its catalog, not verified) |
| `method` | `recorded`, `calculated`, `supplied`, `calculated_from_recorded`, `calculated_from_supplied` |
| `observation_period` | The five history seasons, the raster acquisition dates, or "static at prediction point" |
| `coverage`, `coverage_sufficient` | Per-season status and acquisitions; raster pixel coverage |
| `missing_values` | This section's model features that could not be produced |
| `imputed`, `imputed_items`, `imputation_method` | Imputed seasonal values belonging to this section (e.g. `rainfall_deviation_pct:KHARIF_2021`) |
| `warnings` | Indicator-group messages (e.g. recalculated deviation, straight-line distance) |
| `notes` | Source notes (e.g. the synthetic notice) |
| `limitations` | Source-specific first line (synthetic / unverified / declared-real / no source), then method limitations |

## 3. Real versus synthetic today

| Section | Pilot deployment | Real-data path |
|---|---|---|
| Seasonal NDVI, crop vigour | Synthetic NDVI proxy (simulated acquisitions) | Local NDVI GeoTIFF catalog (Phase 4). No satellite imagery processed |
| Crop history | Synthetic, or supplied | Supplied only |
| Rainfall, drought, temperature | Synthetic, or supplied | Supplied only; no weather provider |
| Irrigation | Synthetic, or supplied | Supplied only; no registry |
| Market and road access | Synthetic road distances, or supplied | Local GeoJSON layers give straight-line distance, which is **not accepted** for the model |
| Loan terms | Supplied by the caller | Supplied by the caller |

## 4. Rules enforced before a score is produced

1. **No substitution.** If a configured real source (raster, vector) cannot cover the parcel, the group becomes `insufficient_data` and the assessment becomes `partially_available`. The synthetic record is not used even if one exists (tested).
2. **No imputation of real or supplied data.** Missing supplied seasons make the assessment `partially_available` (`INSUFFICIENT_INDICATOR_DATA`). The only imputation is Phase 2's own median imputation inside the synthetic dataset. It reproduces the training features, and each value is flagged (260 of 5,000 pilot parcels have at least one).
3. **Definition compatibility.** `distance_to_market_km` must be road-network distance. Straight-line or undeclared distances withhold the score (`INCOMPATIBLE_FEATURE_SOURCE`).
4. **No outcome information.** The indicator provider never loads repayment columns, the outcome season is rejected, and the model input is checked against identifier, location and outcome fields.
5. **Area basis is explicit.** `parcel.farm_area_basis` says whether `loan_amount_per_ha` used the recorded `farm_area_ha` (provider parcels, training definition) or the geodesic area of a supplied boundary.
6. **Extrapolation is visible.** Inputs outside the training-split range are listed under `within_training_range`.

## 5. Storage provenance

`storage` in each response, and `GET /health`, describe the repository:

```json
{"backend": "in_memory", "name": "assessment_results", "durable": false, "shared_across_workers": false,
 "max_items": 1000, "stored": 1, "note": "In-memory storage: results are lost on restart and are not shared between workers"}
```

- `app/storage/repository.py` defines `ResultRepository` with `put`, `get`, `__len__` and `describe`.
  - `InMemoryResultRepository` is a bounded, thread-safe LRU that returns deep copies.
  - Phase 4's `IndicatorStore` is now one of these repositories.
- `create_app(..., assessment_repository=...)` accepts any implementation. A test injects a custom one.
- **No database was added.** The project has no configured database connection: `database/migrations` and `database/seed` are empty placeholders, and no service defines connection settings. A durable backend can be added later by implementing `ResultRepository`. Until then, results are lost on restart and each worker process has its own store.
