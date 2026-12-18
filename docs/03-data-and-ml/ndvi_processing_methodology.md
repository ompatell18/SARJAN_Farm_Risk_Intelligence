# NDVI Processing Methodology (SARJAN 2.0 Phase 4)

> **No satellite imagery has been processed.** The raster pipeline is implemented and tested only on hand-made fixture GeoTIFFs whose values are known. In this deployment, NDVI for model features comes from the Phase 2 **synthetic NDVI proxy** records, which are labelled synthetic in every response.

Code: `app/indicators/vegetation.py`, `app/indicators/providers/raster.py`, `app/indicators/providers/synthetic.py`.

## 1. Definitions (consistent with Phase 2)

Each season is a **time series of acquisitions**. Phase 2 simulated 10 scheduled acquisitions per season with cloud masking. A season needs at least 3 usable acquisitions.

| Level | Quantity | Definition |
|---|---|---|
| Acquisition | parcel NDVI | Mean of the valid pixels intersecting the parcel |
| Season | `ndvi_mean`, `ndvi_min`, `ndvi_max`, `ndvi_std` | Mean, minimum, maximum and population std of the per-acquisition parcel NDVI values |
| Season | crop vigour | `ndvi_max / reference healthy peak NDVI of the crop` (Phase 2 `crop_vigour_index`; cropped seasons only) |
| History (5 seasons) | `ndvi_mean_5s` | Mean of the season means |
| | `ndvi_min_5s` / `ndvi_max_5s` | Minimum of season minima / maximum of season maxima |
| | `ndvi_seasonal_std_5s` | Population std of the season means |
| | `ndvi_intra_season_std_mean` | Mean of the season stds |
| | `ndvi_trend_slope` | OLS slope of the season means against season index 1–5 |
| | `vigour_mean_5s`, `vigour_min_5s`, `vigour_std_5s` | Over cropped seasons |
| | `vigour_trend_slope` | OLS slope over cropped seasons, using their season indices |
| | `poor_vigour_seasons` | Cropped seasons with vigour below 0.70 |
| | `cropped_seasons`, `fallow_seasons`, `crop_diversity_count`, `primary_crop` | From the crop history. The primary crop is the most frequent; ties go to the crop grown first |

## 2. Raster workflow (local GeoTIFFs)

```
catalog.json ──► for each history season ──► for each acquisition GeoTIFF:
   parcel (EPSG:4326) ─► reproject to the raster CRS (pyproj)
   read only a window around the parcel (+1 pixel) ─► rasterio.features.geometry_mask
      pixels whose centre lies inside the parcel
      (parcel smaller than one pixel centre → pixels touching the parcel, recorded)
   valid pixel = finite, not nodata, and value × scale + offset within [-1, 1]
   coverage = valid / intersecting pixels ─► usable if coverage ≥ NDVI_MIN_PIXEL_COVERAGE (0.6)
   record: total_pixels, valid_pixels, coverage, mean/min/max/std, reason if unusable
season stats from usable acquisitions ─► usable < NDVI_MIN_VALID_ACQUISITIONS (3) ⇒ season insufficient_data
5-season aggregation ─► any season insufficient ⇒ NDVI features unavailable (no imputation)
```

Requirements for `catalog.json`:
- `name`;
- `is_synthetic`, which is **required** and drives labelling;
- `source_description`;
- optional `sensor`, `value_scale` and `value_offset` (for example 0.0001 for integer-scaled NDVI);
- `acquisitions[]`, each with `file`, `season_id` and `acquisition_date`.

Files must stay inside the folder, and acquisitions for the outcome season (Rabi 2023-24) are rejected. Rasters must have a CRS with an EPSG code. Projected and geographic rasters are both supported.

### Verified on local test rasters

The fixture is a 40 × 40 grid of 10 m pixels in UTM 43N, with NDVI = base + 0.01 × column. The parcel is a 100 m square aligned to columns 10–19.

| Case | Expected | Result |
|---|---|---|
| Base 0.30, all valid | 100 pixels; mean 0.445; min 0.40; max 0.49; std 0.0287 | exact |
| Half the parcel set to nodata | 50 valid pixels, coverage 0.5, unusable at 0.6, mean 0.47 | exact |
| Out-of-range values (3.0) on 2 columns | 80 valid pixels | exact |
| int16 × 10000 with scale 0.0001 | mean 0.445 | exact |
| EPSG:4326 raster | constant 0.62 | exact |
| Parcel outside the extent / partly outside | unusable, "outside raster extent" / coverage counted on covered pixels only | as expected |
| 3 m parcel inside one pixel | 1 pixel, "touching" selection recorded | as expected |
| 5 seasons × 3 acquisitions | season mean base+0.195, min base+0.145, max base+0.245, std 0.0408 | exact |
| 2 acquisitions per season | every season insufficient, vegetation insufficient_data, model input unavailable | as expected |

## 3. Synthetic provider (current default)

The Phase 2 `seasonal_ndvi` records already contain per-season statistics of simulated cloud-masked acquisitions (`ndvi_obs_valid` out of `ndvi_obs_scheduled`), with `source = SYNTHETIC_SATELLITE_PROXY`. The engine aggregates them with the formulas above. Its vegetation features match the Phase 2 training features for all 5,000 pilot parcels within 1e-5.

14 of 25,000 parcel-seasons lack enough simulated clear acquisitions. For those, the synthetic provider applies the **same hierarchical median imputation Phase 2 used** (district × season × crop, then district × season, then season), only within the synthetic dataset. Each such value is flagged in `provenance.imputed_items`. This keeps synthetic parcels consistent with training and is never applied to real raster data.

## 4. Supplied NDVI

Season statistics can be supplied in the request (`ndvi_seasons`). They are labelled `user_supplied`, with `is_synthetic: null`. Vigour is recomputed from the supplied `ndvi_max`. Because supplied values are rounded to 4 decimals, vigour can differ from the recorded synthetic value by up to about 1e-4.

## 5. Limitations

- Zonal mean uses pixel centres. It is not area-weighted for partly covered edge pixels.
- Mixed pixels at field edges and parcels smaller than a pixel are flagged but not corrected.
- The NDVI value range is checked, but cloud and shadow masking must already be applied in the supplied rasters (nodata).
- The crop reference peak NDVI values come from the Phase 2 crop profiles, not from calibration against field data.
