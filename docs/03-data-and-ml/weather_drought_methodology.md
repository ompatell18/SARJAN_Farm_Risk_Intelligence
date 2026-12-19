# Weather, Drought, Irrigation and Market-Access Methodology (Kshetrapal Phase 4)

> No observed weather, irrigation, market or road data is used. Today these indicators come from **synthetic** Phase 2 records, or from values supplied in the request. The formulas are the Phase 2 definitions, so outputs feed the Phase 3 model unchanged.

Code: `app/indicators/weather.py`, `irrigation.py`, `market.py`.

## 1. Seasonal weather (per history season)

| Quantity | Definition |
|---|---|
| Seasonal rainfall | `rainfall_mm` (season total) and `rainfall_normal_mm` |
| Rainfall deviation | `(rainfall / normal − 1) × 100`, rounded to 2 dp. Recalculated whenever rainfall and normal are present; a supplied deviation that disagrees by more than 0.05 pp is reported and replaced |
| Maximum temperature | `tmax_mean_c`: seasonal mean of daily maxima |
| Temperature anomaly | `tmax_anomaly_c`: deviation from the seasonal baseline |
| Heat-stress days | Days with Tmax above **35 °C (Kharif)** or **32 °C (Rabi)**. Calculated from `daily_tmax_c` when supplied, otherwise taken as given. A contradiction between the two is rejected |
| Drought index | `max(0, −SPI) + 0.3 × max(0, Tmax anomaly)`, where SPI-like `z = (ln(rain/normal) + cv²/2) / cv` for a log-normal seasonal total |
| Drought class / level | Cuts at 0.5, 1.0, 1.5 and 2.0 give NONE (0), MILD (1), MODERATE (2), SEVERE (3), EXTREME (4). A supplied level is accepted only if it agrees with the index (a 1e-3 tolerance at cut points allows for rounding) |

In Phase 2 the drought index is **regional**: the same value for every parcel in a district and season. Phase 3 declares the four drought features as regional observations.

## 2. History features (5 seasons)

| Feature | Definition |
|---|---|
| `rainfall_dev_mean_pct` / `_std_pct` / `_min_pct` | Mean / population std / minimum of the seasonal deviations |
| `tmax_mean_c` | Mean of seasonal Tmax |
| `tmax_anomaly_std_c` | Population std of the seasonal anomalies (temperature variability) |
| `heat_stress_days_mean` | Mean heat-stress days per season |
| `drought_index_mean` / `drought_index_max` | Mean / worst seasonal index (drought severity) |
| `drought_exposure_seasons` | Seasons at level ≥ 2 (MODERATE or worse) |
| `severe_drought_seasons` | Seasons at level ≥ 3 (SEVERE or worse) |

The engine's results match the Phase 2 interim table (tests check 200 parcels within 1e-4; all 5,000 pilot parcels match within 1e-4).

**Missing data.** A season without rainfall makes the three rainfall features unavailable; nothing is imputed. Only inside the synthetic dataset does the provider apply Phase 2's district × season median to simulated rain-gauge gaps: 252 of 25,000 pilot parcel-seasons. Each one is flagged as imputed.

## 3. Irrigation

| Feature | Rule |
|---|---|
| `irrigation_available`, `irrigation_type` | Must agree: unavailable exactly when the type is `NONE`. Types: CANAL, TUBEWELL, OPEN_WELL, DRIP_SPRINKLER, TANK, NONE |
| `irrigation_reliability`, `irrigated_area_fraction` | In [0, 1]; both must be 0 without irrigation |
| Seasonal water availability | `buffer = reliability × fraction`. It is eroded by the effective rainfall deficit (`1 − erosion(type) × deficit`, where Rabi uses 0.4 × its own deficit + 0.6 × the preceding Kharif deficit), then topped up by rainfall adequacy (`min(rain/normal, 1.2)/1.2`, halved in Rabi) |
| `water_availability_index` | Mean of the five seasonal values. Recorded or supplied seasonal values take precedence; a parcel-level value is accepted when seasonal values are absent |

The seasonal formula reproduces the Phase 2 recorded values within 0.0013 (mean 0.0002) for 1,425 pilot parcels with complete rainfall. The per-type erosion parameters are **Phase 2 modelling assumptions**, not field-calibrated values. Recorded synthetic irrigation is always labelled synthetic and is never presented as a survey or registry observation.

## 4. Market accessibility

- **Centroid:** the parcel centroid computed in UTM (see the geometry methodology).
- **Market distance:** geodesic (`pyproj.Geod.inv`) from the centroid to the nearest point in a local market layer.
- **Paved-road distance:** geodesic distance to the nearest `PAVED_ALL_WEATHER` line. The lines are projected to an azimuthal-equidistant CRS centred on the centroid, where distances from the centre are true geodesic distances.
- **`road_type`:** the surface class of the nearest road of any class.
- **`road_access_index`** = road-type score (paved 1.0, gravel 0.65, kuchcha 0.35) × exp(−paved distance / 8 km).
- **`market_access_index`** = 0.6 × exp(−market distance / 30 km) + 0.4 × road_access_index.

Verified in tests:
- 1° of latitude at 30° N comes to 110.86 km.
- The point-to-line distance equals the geodesic distance to the perpendicular foot.
- Recomputing the indices from the recorded synthetic distances matches the recorded indices within 2e-3 (the recorded distances are rounded).

**Important difference:** Phase 2 defines `distance_to_market_km` as a **road (network) distance**. Distances from vector layers are straight-line and under-state travel distance, so every such result carries a warning. No real market list or road network is bundled. Synthetic market-access records (with synthetic market ids) are labelled synthetic.
