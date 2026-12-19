# Geospatial & Agricultural Indicator Engine – Architecture (Kshetrapal Phase 4)

> **Current data status.** Everything the engine returns today comes from one of three places:
> - the **synthetic** Phase 2 dataset;
> - data **supplied in the request** (its origin is not verified);
> - local raster or vector files whose catalog declares whether they are real or synthetic.
>
> **No real Sentinel-2 imagery, weather observations, irrigation surveys, market locations or road networks have been processed.** The tests use only hand-made fixture rasters and layers.

Code: `services/ai-geo-engine/app/indicators/`. The calculations do not depend on FastAPI. The routes in `app/api/v1/indicators.py` only translate between HTTP and the engine.

## 1. Components

```
                    POST /indicators/calculate · /geometry/validate · GET /indicators/{id} · /health
                                               │  (app/api/v1/indicators.py, app/schemas/indicators.py)
                                               ▼
┌────────────────────────────── IndicatorEngine (engine.py) ───────────────────────────────┐
│ 1. geometry.py      WKT → validate → EPSG:4326 → geodesic area, UTM cross-check, centroid │
│ 2. source resolution per domain (request > configured real source > synthetic record)    │
│ 3. vegetation.py    zonal NDVI → season stats → 5-season NDVI + crop-vigour features      │
│    weather.py       rainfall deviation, temperature, heat stress, drought features        │
│    irrigation.py    validation, water availability                                       │
│    market.py        centroid distances (geodesic), road/market access indices            │
│ 4. provenance.py    Provenance per indicator group + data-quality summary                │
│ 5. model_input.py   → exact Phase 3 input (59 encoded features), validated               │
│ 6. store.py         in-memory LRU of results (for GET /indicators/{parcel_id})            │
└───────────────┬───────────────────────────┬──────────────────────────────┬────────────────┘
                ▼                           ▼                              ▼
  providers/synthetic.py        providers/raster.py              providers/vector.py
  Phase 2 synthetic records     local NDVI GeoTIFFs +            local GeoJSON markets/roads +
  (SHA-256 verified,            catalog.json (is_synthetic       kshetrapal_metadata (is_synthetic
   always labelled synthetic)   declared, required)              declared, required)
```

| Module | Responsibility |
|---|---|
| `geometry.py` | Parse and validate WKT, transform the CRS, compute geodesic area and perimeter, UTM cross-check, centroid |
| `vegetation.py` | Rasterio zonal statistics, per-season temporal statistics, 5-season NDVI and vigour aggregation |
| `weather.py` | Rainfall deviation, heat-stress days, SPI-like drought index and classes, 5-season aggregation |
| `irrigation.py` | Irrigation record validation, seasonal and parcel water-availability index |
| `market.py` | Geodesic point and line distances, road and market accessibility indices |
| `providers/` | Data sources behind small interfaces (`base.py`) |
| `engine.py` | Orchestration, source selection, provenance, data-quality summary, storage |
| `model_input.py` | Conversion and validation against the Phase 3 feature contract |
| `seasons.py` | History-season calendar (from the Phase 2 generator); rejects the outcome season |

## 2. Calculation workflow

```
request ──► geometry valid? ──no──► 422 with messages
               │yes
               ▼
   for each domain: choose source ─► none ──► group "unavailable"
               │
               ▼
   season records ─► completeness checks (5 history seasons, outcome season rejected)
               │
               ▼
   aggregate (Phase 2 formulas) ─► group status ok | insufficient_data | invalid
               │
               ▼
   provenance + data_quality ─► model_input: ready | unavailable (missing list) | invalid (schema errors)
               │
               ▼
   store result (memory) ─► response
```

## 3. Source resolution and the no-fallback rule

| Domain | `auto` order | Can be forced to |
|---|---|---|
| NDVI | request → raster catalog (if configured) → synthetic record | `supplied`, `raster`, `synthetic` |
| Crop history | request → synthetic record | `supplied`, `synthetic` |
| Weather / drought | request → synthetic record | `supplied`, `synthetic` |
| Irrigation | request → synthetic record | `supplied`, `synthetic` |
| Market access | request → vector layers (if configured) → synthetic record | `supplied`, `vector`, `synthetic` |
| Loan terms (for model input) | request → synthetic proposed terms | `supplied`, `synthetic` |

If a configured real source cannot cover a parcel (the parcel is outside the raster extent, there are too few usable acquisitions, or a layer has no paved road), the group becomes `insufficient_data` and the model input becomes `unavailable`. **The engine never substitutes synthetic values for missing real measurements.** The tests check this.

## 4. Startup and configuration

`main.py` builds the engine from environment settings. Providers are loaded in the FastAPI lifespan. A failing provider is reported by `/indicators/health` (status `degraded`) and never stops the app. No model is trained at startup.

| Variable | Default | Meaning |
|---|---|---|
| `INDICATOR_SYNTHETIC_DATASET_DIR` | `data/synthetic/pilot` | Phase 2 dataset used as the synthetic provider |
| `NDVI_RASTER_DIR` | *(empty)* | Folder with NDVI GeoTIFFs and `catalog.json` |
| `MARKETS_GEOJSON`, `ROADS_GEOJSON` | *(empty)* | Local market-point and road-line layers |
| `PARCEL_MIN_AREA_HA`, `PARCEL_MAX_AREA_HA` | 0.01 / 100 | Plausible parcel area range |
| `NDVI_MIN_PIXEL_COVERAGE` | 0.6 | Share of parcel pixels that must be valid for an acquisition to count |
| `NDVI_MIN_VALID_ACQUISITIONS` | 3 | Usable acquisitions needed per season (same as Phase 2) |
| `INDICATOR_CACHE_SIZE` | 1000 | In-memory result store size |

## 5. Adding real data later

- **Sentinel-2 or other NDVI.** Prepare single-band NDVI GeoTIFFs locally, list them in `catalog.json` with `"is_synthetic": false` and a `source_description`, and set `NDVI_RASTER_DIR`. No engine code changes. The acquisition time series and coverage rules apply as they are.
- **Weather grids.** Implement a provider that returns `WeatherSeason` records (rainfall, normal, Tmax, anomaly, heat days or daily Tmax, drought index or SPI) and register it in `engine._weather`.
- **Market and road data.** Supply GeoJSON layers with `kshetrapal_metadata`. A road-network routing provider could replace straight-line market distance; see the limitations.

## 6. Persistence

`GET /indicators/{parcel_id}` returns either the last result calculated in this process (an in-memory LRU, lost on restart and not shared between workers) or a fresh calculation from the synthetic provider record. No database was added in Phase 4.
