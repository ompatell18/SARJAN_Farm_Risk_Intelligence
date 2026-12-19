# Kshetrapal Synthetic Agricultural Dataset - Data Dictionary

> **All records are synthetic.** NDVI values are simulated satellite proxies, not Sentinel-2
> observations. Credit outcomes are proxy labels and cannot establish real-world creditworthiness.
> District and state names are real places used only to anchor plausible agro-climatic conditions;
> parcels, villages, measurements and loans are generated.

Model-training column legend: `yes - model feature` columns appear in `processed/model_features`; 
`target` is the proxy label; all other values explain why the column is excluded from training.

## `raw/parcels`

Raw synthetic parcel register (1 row per parcel).

| Feature | Type | Unit | Valid range | Description | Synthetic | Model training |
|---|---|---|---|---|---|---|
| `parcel_id` | str | - | SYN-<state>-<district>-<6 digits>, unique | Synthetic parcel identifier. | yes | no - identifier / join key |
| `state` | str | - | one of 13 Indian states in reference table | State containing the synthetic parcel (real name). | no (real place name) | no - location identifier (excluded to avoid geographic redlining; agro-climatic signal enters via indicators) |
| `state_code` | str | - | 2-letter code | Short state code used in identifiers. | no (real place code) | no - location identifier (excluded to avoid geographic redlining; agro-climatic signal enters via indicators) |
| `district` | str | - | one of 21 agricultural districts | District containing the synthetic parcel (real name). | no (real place name) | no - location identifier (excluded to avoid geographic redlining; agro-climatic signal enters via indicators) |
| `district_code` | str | - | 3-letter code | Short district code used in identifiers. | no (synthetic code) | no - location identifier (excluded to avoid geographic redlining; agro-climatic signal enters via indicators) |
| `village` | str | - | synthetic toponym | Synthetic village name built from generic name parts; any match with a real village is coincidental. | yes | no - location identifier (excluded to avoid geographic redlining; agro-climatic signal enters via indicators) |
| `village_code` | str | - | <district>-V<3 digits> | Unique synthetic village code within the district. | yes | no - location identifier (excluded to avoid geographic redlining; agro-climatic signal enters via indicators) |
| `agro_climatic_zone` | str | - | categorical | Indicative agro-climatic zone of the district. | no (indicative label) | no - location identifier (excluded to avoid geographic redlining; agro-climatic signal enters via indicators) |
| `latitude` | float64 | decimal degrees (WGS84) | 6.5 to 37.5 | Parcel centroid latitude, sampled around a real district centroid. | yes | no - location identifier (excluded to avoid geographic redlining; agro-climatic signal enters via indicators) |
| `longitude` | float64 | decimal degrees (WGS84) | 68.0 to 97.5 | Parcel centroid longitude, sampled around a real district centroid. | yes | no - location identifier (excluded to avoid geographic redlining; agro-climatic signal enters via indicators) |
| `farm_area_ha` | float64 | hectares | 0.2 to 25 | Parcel area; log-normal around the district median landholding. | yes | yes - with fairness review (correlates with landholding size) |
| `soil_type` | str | - | ALLUVIAL \| BLACK_COTTON \| RED_LATERITE \| ARID_SANDY | Dominant soil group. | yes | yes - model feature |
| `boundary_wkt` | str | WKT, EPSG:4326, lon lat | closed 5-point POLYGON | Rotated rectangular parcel boundary whose area equals farm_area_ha; load into PostGIS with ST_GeomFromText(boundary_wkt, 4326). | yes | no - metadata / provenance |
| `crs_epsg` | int64 | - | 4326 | Coordinate reference system of latitude/longitude/boundary_wkt. | no | no - metadata / provenance |
| `data_origin` | str | - | SYNTHETIC | Provenance flag; always SYNTHETIC. | no | no - metadata / provenance |

## `raw/crop_history`

Raw five-season crop history (5 rows per parcel).

| Feature | Type | Unit | Valid range | Description | Synthetic | Model training |
|---|---|---|---|---|---|---|
| `record_id` | str | - | <parcel_id>-S<1..5>, unique | Parcel-season record key. | yes | no - identifier / join key |
| `parcel_id` | str | - | FK -> parcels | Parcel identifier. | yes | no - identifier / join key |
| `season_index` | int64 | - | 1 to 5 | Chronological season number (1 = oldest). | yes | no - metadata / provenance |
| `season_id` | str | - | KHARIF_YYYY \| RABI_YYYY_YY | Agricultural season identifier. | yes | no - metadata / provenance |
| `sowing_season` | str | - | KHARIF \| RABI | Sowing season type (Kharif = monsoon, Rabi = post-monsoon/winter). | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `agri_year` | str | - | YYYY-YY | Agricultural year (July-June). | yes | no - metadata / provenance |
| `crop_type` | str | - | RICE, WHEAT, COTTON, SOYBEAN, MAIZE, GROUNDNUT, PIGEON_PEA, PEARL_MILLET, SORGHUM, MUSTARD, CHICKPEA, FALLOW | Crop grown in the season; FALLOW = no crop sown (including Rabi seasons blocked by a late long-duration Kharif harvest). | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `is_fallow` | bool | boolean | true/false | True when no crop was grown. | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `sowing_date` | datetime64[s] | date | Jun-Jul (Kharif), Oct-Dec (Rabi); null if FALLOW | Synthetic sowing date. Structurally missing for fallow seasons. | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `harvest_date` | datetime64[s] | date | sowing_date + crop_duration_days; null if FALLOW | Synthetic harvest date. Structurally missing for fallow seasons. | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `crop_duration_days` | int64 | days | 0 (FALLOW) or 70 to 180 | Sowing-to-harvest duration within the crop's agronomic range. | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `crop_vigour_index` | float64 | ratio | ~0.25 to 1.35; null if FALLOW or NDVI unobserved | Observed peak NDVI divided by the crop's reference healthy peak NDVI (relative canopy vigour). | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `vigour_class` | str | - | POOR (<0.70) \| FAIR (<0.85) \| GOOD (<1.00) \| EXCELLENT \| NOT_APPLICABLE \| UNOBSERVED | Banded crop vigour. NOT_APPLICABLE = fallow, UNOBSERVED = insufficient cloud-free NDVI. | yes | indirect - seasonal raw input aggregated into parcel-level features |

## `raw/seasonal_ndvi`

Raw five-season synthetic NDVI satellite proxies (5 rows per parcel).

| Feature | Type | Unit | Valid range | Description | Synthetic | Model training |
|---|---|---|---|---|---|---|
| `record_id` | str | - | <parcel_id>-S<1..5> | Parcel-season record key. | yes | no - identifier / join key |
| `parcel_id` | str | - | FK -> parcels | Parcel identifier. | yes | no - identifier / join key |
| `season_index` | int64 | - | 1 to 5 | Chronological season number. | yes | no - metadata / provenance |
| `season_id` | str | - | KHARIF_YYYY \| RABI_YYYY_YY | Agricultural season identifier. | yes | no - metadata / provenance |
| `ndvi_obs_scheduled` | int64 | count | config (default 10) | Simulated acquisitions per season before cloud masking. | yes | no - metadata / provenance |
| `ndvi_obs_valid` | int64 | count | 0 to ndvi_obs_scheduled | Cloud-free acquisitions retained. | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `cloud_masked_pct` | float64 | % | 0 to 100 | Share of acquisitions removed by simulated cloud cover. | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `ndvi_mean` | float64 | NDVI (unitless) | -1 to 1 (realistic 0.05 to 0.85); null if < min valid obs | Seasonal average NDVI of cloud-free acquisitions. SYNTHETIC SATELLITE PROXY, not Sentinel-2. | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `ndvi_min` | float64 | NDVI | -1 to 1; null if < min valid obs | Seasonal minimum NDVI (synthetic proxy). | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `ndvi_max` | float64 | NDVI | -1 to 1 (<= 0.95); null if < min valid obs | Seasonal maximum (peak) NDVI (synthetic proxy). | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `ndvi_std` | float64 | NDVI | 0 to 1; null if < min valid obs | Within-season NDVI standard deviation (phenological amplitude). | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `ndvi_quality_flag` | str | - | OK \| INSUFFICIENT_CLEAR_OBS | Whether enough cloud-free acquisitions exist to report NDVI statistics. | yes | no - metadata / provenance |
| `source` | str | - | SYNTHETIC_SATELLITE_PROXY | Explicit provenance: simulated phenology curve, not an actual Sentinel-2 observation. | yes | no - metadata / provenance |

## `raw/irrigation`

Raw irrigation attributes (1 row per parcel).

| Feature | Type | Unit | Valid range | Description | Synthetic | Model training |
|---|---|---|---|---|---|---|
| `parcel_id` | str | - | FK -> parcels | Parcel identifier. | yes | no - identifier / join key |
| `irrigation_available` | bool | boolean / 0-1 | true/false | Parcel has an assured irrigation source. | yes | yes - model feature |
| `irrigation_type` | str | - | CANAL \| TUBEWELL \| OPEN_WELL \| DRIP_SPRINKLER \| TANK \| NONE | Primary irrigation source; NONE when not available. | yes | yes - model feature |
| `irrigation_reliability` | float64 | fraction | 0 to 1 (0 if NONE) | Share of crop water demand reliably met by the source (Beta-distributed by type). | yes | yes - model feature |
| `irrigated_area_fraction` | float64 | fraction | 0 to 1 (0 if NONE, >=0.2 otherwise) | Share of the parcel the source can irrigate. | yes | yes - model feature |
| `water_availability_index` | float64 | index | 0 to 1 | Mean over the five history seasons of seasonal water availability (irrigation buffer, eroded by drought, topped up by rainfall adequacy). | yes | yes - model feature |

## `raw/weather_seasonal`

Raw five-season weather and drought records (5 rows per parcel).

| Feature | Type | Unit | Valid range | Description | Synthetic | Model training |
|---|---|---|---|---|---|---|
| `record_id` | str | - | <parcel_id>-S<1..5> | Parcel-season record key. | yes | no - identifier / join key |
| `parcel_id` | str | - | FK -> parcels | Parcel identifier. | yes | no - identifier / join key |
| `season_index` | int64 | - | 1 to 5 | Chronological season number. | yes | no - metadata / provenance |
| `season_id` | str | - | KHARIF_YYYY \| RABI_YYYY_YY | Agricultural season identifier. | yes | no - metadata / provenance |
| `rainfall_normal_mm` | float64 | mm | > 0 | District long-period-average rainfall for the season window. | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `rainfall_mm` | float64 | mm | >= 0; null for simulated rain-gauge gaps (~1%) | Seasonal rainfall at the parcel. | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `rainfall_deviation_pct` | float64 | % | >= -100; null where rainfall_mm is null | (rainfall_mm / rainfall_normal_mm - 1) x 100. | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `tmax_mean_c` | float64 | deg C | 15 to 48 | Season-mean daily maximum temperature. | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `tmin_mean_c` | float64 | deg C | 0 to 35, < tmax_mean_c | Season-mean daily minimum temperature. | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `tmax_anomaly_c` | float64 | deg C | -5 to 6 | Deviation of tmax_mean_c from the district seasonal baseline. | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `heat_stress_days` | int64 | days | 0 to 120 | Days above 35 C (Kharif) or 32 C (Rabi) during the season. | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `drought_index` | float64 | index | >= 0 | Regional drought index: max(0, -SPI-like rainfall z) + 0.3 x max(0, heat anomaly). | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `drought_severity_class` | str | - | NONE \| MILD \| MODERATE \| SEVERE \| EXTREME | Banded drought_index (cuts 0.5, 1.0, 1.5, 2.0). | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `drought_severity_level` | int64 | ordinal | 0 to 4 | Numeric form of drought_severity_class. | yes | indirect - seasonal raw input aggregated into parcel-level features |
| `water_availability_index` | float64 | index | 0 to 1 | Seasonal water availability from irrigation and rainfall adequacy. | yes | indirect - seasonal raw input aggregated into parcel-level features |

## `raw/market_access`

Raw market and road accessibility (1 row per parcel).

| Feature | Type | Unit | Valid range | Description | Synthetic | Model training |
|---|---|---|---|---|---|---|
| `parcel_id` | str | - | FK -> parcels | Parcel identifier. | yes | no - identifier / join key |
| `nearest_market_id` | str | - | <district>-MKT<2 digits> | Synthetic identifier of the nearest agricultural market (mandi). | yes | no - identifier / join key |
| `distance_to_market_km` | float64 | km | 0.5 to 80 | Road distance to the nearest agricultural market. | yes | yes - model feature |
| `road_type` | str | - | PAVED_ALL_WEATHER \| GRAVEL \| KUCHCHA | Type of road connecting the parcel/village. | yes | yes - model feature |
| `distance_to_paved_road_km` | float64 | km | 0 to 25 | Distance to the nearest all-weather paved road. | yes | yes - model feature |
| `road_access_index` | float64 | index | 0 to 1 | Road accessibility proxy: road-type score x exp(-paved distance / 8 km). | yes | yes - model feature |
| `market_access_index` | float64 | index | 0 to 1 | 0.6 x exp(-market distance / 30 km) + 0.4 x road_access_index. | yes | yes - model feature |

## `raw/credit_outcomes`

Raw synthetic loan and proxy outcome labels (1 row per parcel).

| Feature | Type | Unit | Valid range | Description | Synthetic | Model training |
|---|---|---|---|---|---|---|
| `loan_id` | str | - | SYN-LN-<7 digits>, unique | Synthetic loan identifier (one loan per parcel). | yes | no - identifier / join key |
| `parcel_id` | str | - | FK -> parcels | Parcel identifier. | yes | no - identifier / join key |
| `loan_product` | str | - | KCC_CROP_LOAN_SYNTHETIC | Synthetic seasonal crop-loan product. | yes | no - metadata / provenance |
| `sanction_season_id` | str | - | season after the 5-season history | Season financed by the loan (outcome season). All features use only earlier seasons. | yes | no - metadata / provenance |
| `financed_crop` | str | - | crop code (never FALLOW) | Crop declared for financing at sanction. | yes | no - metadata / provenance |
| `scale_of_finance_inr_ha` | int64 | INR / ha | 28,000 to 70,000 | Indicative per-hectare scale of finance of the financed crop. | yes | no - metadata / provenance |
| `loan_amount_inr` | int64 | INR | > 0, rounded to 100 | Sanctioned amount = area x scale of finance x loan_to_sof_ratio. Known at sanction. | yes | yes - model feature |
| `loan_to_sof_ratio` | float64 | ratio | 0.30 to 1.80 | Sanctioned amount relative to scale of finance (leverage). Known at sanction. | yes | yes - model feature |
| `tenure_months` | int64 | months | 12 | Loan tenure. | yes | no - metadata / provenance |
| `observation_window_months` | int64 | months | 12 | Performance window used to define the outcome. | yes | no - metadata / provenance |
| `max_days_past_due` | int64 | days | 0 to 365 | Worst delinquency in the observation window. | yes | no - outcome information (target leakage) |
| `restructured_flag` | bool | boolean | true/false | Loan restructured (e.g. calamity relief) in the window. | yes | no - outcome information (target leakage) |
| `target_high_risk` | int8 | binary | 0 \| 1 | PROXY LABEL. 1 = max_days_past_due >= 90 or restructured (higher-risk synthetic outcome); 0 = lower-risk. | yes | target |
| `label_definition_version` | str | - | v1 | Version of the label definition. | yes | no - metadata / provenance |

## `interim/agri_indicators`

Interim parcel-level agricultural / NDVI indicators.

| Feature | Type | Unit | Valid range | Description | Synthetic | Model training |
|---|---|---|---|---|---|---|
| `parcel_id` | str | - | FK -> parcels | Parcel identifier. | yes | no - identifier / join key |
| `ndvi_mean_5s` | float64 | NDVI | 0 to 1 | Mean of seasonal ndvi_mean over the five seasons (after imputation). | yes | yes - model feature |
| `ndvi_min_5s` | float64 | NDVI | 0 to 1, <= ndvi_mean_5s | Minimum of seasonal ndvi_min. | yes | yes - model feature |
| `ndvi_max_5s` | float64 | NDVI | 0 to 1, >= ndvi_mean_5s | Maximum of seasonal ndvi_max. | yes | yes - model feature |
| `ndvi_seasonal_std_5s` | float64 | NDVI | >= 0 | Std. dev. of the five seasonal NDVI means (inter-season NDVI variability). | yes | yes - model feature |
| `ndvi_intra_season_std_mean` | float64 | NDVI | >= 0 | Mean within-season NDVI std. dev. (canopy development amplitude). | yes | yes - model feature |
| `ndvi_trend_slope` | float64 | NDVI / season | ~ -0.2 to 0.2 | OLS slope of seasonal NDVI mean vs season index (vegetation trend). | yes | yes - model feature |
| `vigour_mean_5s` | float64 | ratio | ~0.3 to 1.3 | Mean crop vigour index over cropped seasons. | yes | yes - model feature |
| `vigour_min_5s` | float64 | ratio | <= vigour_mean_5s | Worst crop vigour over cropped seasons. | yes | yes - model feature |
| `vigour_std_5s` | float64 | ratio | >= 0 | Std. dev. of crop vigour over cropped seasons (production stability). | yes | yes - model feature |
| `vigour_trend_slope` | float64 | ratio / season | ~ -0.3 to 0.3 | OLS slope of crop vigour over cropped seasons (crop-mix-neutral vegetation trend). | yes | yes - model feature |
| `poor_vigour_seasons` | int64 | count | 0 to 5 | Cropped seasons with vigour index < 0.70. | yes | yes - model feature |
| `cropped_seasons` | int64 | count | 0 to 5 | Seasons with a crop. | yes | yes - model feature |
| `fallow_seasons` | int64 | count | 0 to 5 | Seasons left fallow (= 5 - cropped_seasons). | yes | yes - model feature |
| `crop_diversity_count` | int64 | count | 0 to 5 | Distinct crops grown over the five seasons. | yes | yes - model feature |
| `primary_crop` | str | - | crop code | Most frequent crop over cropped seasons (earliest wins ties). | yes | yes - model feature |
| `ndvi_imputed_seasons` | int64 | count | 0 to 5 | Seasons whose NDVI statistics were imputed due to cloud gaps. | yes | yes - model feature |

## `interim/weather_drought_indicators`

Interim parcel-level weather and drought indicators.

| Feature | Type | Unit | Valid range | Description | Synthetic | Model training |
|---|---|---|---|---|---|---|
| `parcel_id` | str | - | FK -> parcels | Parcel identifier. | yes | no - identifier / join key |
| `annual_rainfall_normal_mm` | float64 | mm | 300 to 1,500 | District annual normal rainfall (agro-climatic context). | no (indicative reference value) | yes - model feature |
| `rainfall_dev_mean_pct` | float64 | % | >= -100 | Mean seasonal rainfall deviation over five seasons. | yes | yes - model feature |
| `rainfall_dev_std_pct` | float64 | % | >= 0 | Std. dev. of seasonal rainfall deviation (historical weather variability). | yes | yes - model feature |
| `rainfall_dev_min_pct` | float64 | % | >= -100 | Worst seasonal rainfall deviation. | yes | yes - model feature |
| `tmax_mean_c` | float64 | deg C | 15 to 48 | Mean of seasonal mean maximum temperature. | yes | yes - model feature |
| `tmax_anomaly_std_c` | float64 | deg C | >= 0 | Std. dev. of seasonal temperature anomalies (temperature variability). | yes | yes - model feature |
| `heat_stress_days_mean` | float64 | days / season | 0 to 120 | Mean heat-stress days per season. | yes | yes - model feature |
| `drought_index_mean` | float64 | index | >= 0 | Mean seasonal drought index. | yes | yes - model feature |
| `drought_index_max` | float64 | index | >= drought_index_mean | Worst seasonal drought index (drought severity). | yes | yes - model feature |
| `drought_exposure_seasons` | int64 | count | 0 to 5 | Seasons with drought severity >= MODERATE (drought exposure). | yes | yes - model feature |
| `severe_drought_seasons` | int64 | count | 0 to 5, <= drought_exposure_seasons | Seasons with drought severity >= SEVERE. | yes | yes - model feature |
| `rainfall_imputed_seasons` | int64 | count | 0 to 5 | Seasons whose rainfall deviation was imputed (rain-gauge gaps). | yes | yes - model feature |

## `processed/model_features`

Processed model-ready table: history-only features + target (no missing values).

| Feature | Type | Unit | Valid range | Description | Synthetic | Model training |
|---|---|---|---|---|---|---|
| `parcel_id` | str | - | FK -> parcels | Parcel identifier. | yes | no - identifier / join key |
| `farm_area_ha` | float64 | hectares | 0.2 to 25 | Parcel area; log-normal around the district median landholding. | yes | yes - with fairness review (correlates with landholding size) |
| `irrigation_available` | int8 | boolean / 0-1 | true/false | Parcel has an assured irrigation source. | yes | yes - model feature |
| `irrigation_reliability` | float64 | fraction | 0 to 1 (0 if NONE) | Share of crop water demand reliably met by the source (Beta-distributed by type). | yes | yes - model feature |
| `irrigated_area_fraction` | float64 | fraction | 0 to 1 (0 if NONE, >=0.2 otherwise) | Share of the parcel the source can irrigate. | yes | yes - model feature |
| `water_availability_index` | float64 | index | 0 to 1 | Mean over the five history seasons of seasonal water availability (irrigation buffer, eroded by drought, topped up by rainfall adequacy). | yes | yes - model feature |
| `distance_to_market_km` | float64 | km | 0.5 to 80 | Road distance to the nearest agricultural market. | yes | yes - model feature |
| `distance_to_paved_road_km` | float64 | km | 0 to 25 | Distance to the nearest all-weather paved road. | yes | yes - model feature |
| `road_access_index` | float64 | index | 0 to 1 | Road accessibility proxy: road-type score x exp(-paved distance / 8 km). | yes | yes - model feature |
| `market_access_index` | float64 | index | 0 to 1 | 0.6 x exp(-market distance / 30 km) + 0.4 x road_access_index. | yes | yes - model feature |
| `ndvi_mean_5s` | float64 | NDVI | 0 to 1 | Mean of seasonal ndvi_mean over the five seasons (after imputation). | yes | yes - model feature |
| `ndvi_min_5s` | float64 | NDVI | 0 to 1, <= ndvi_mean_5s | Minimum of seasonal ndvi_min. | yes | yes - model feature |
| `ndvi_max_5s` | float64 | NDVI | 0 to 1, >= ndvi_mean_5s | Maximum of seasonal ndvi_max. | yes | yes - model feature |
| `ndvi_seasonal_std_5s` | float64 | NDVI | >= 0 | Std. dev. of the five seasonal NDVI means (inter-season NDVI variability). | yes | yes - model feature |
| `ndvi_intra_season_std_mean` | float64 | NDVI | >= 0 | Mean within-season NDVI std. dev. (canopy development amplitude). | yes | yes - model feature |
| `ndvi_trend_slope` | float64 | NDVI / season | ~ -0.2 to 0.2 | OLS slope of seasonal NDVI mean vs season index (vegetation trend). | yes | yes - model feature |
| `vigour_mean_5s` | float64 | ratio | ~0.3 to 1.3 | Mean crop vigour index over cropped seasons. | yes | yes - model feature |
| `vigour_min_5s` | float64 | ratio | <= vigour_mean_5s | Worst crop vigour over cropped seasons. | yes | yes - model feature |
| `vigour_std_5s` | float64 | ratio | >= 0 | Std. dev. of crop vigour over cropped seasons (production stability). | yes | yes - model feature |
| `vigour_trend_slope` | float64 | ratio / season | ~ -0.3 to 0.3 | OLS slope of crop vigour over cropped seasons (crop-mix-neutral vegetation trend). | yes | yes - model feature |
| `poor_vigour_seasons` | int64 | count | 0 to 5 | Cropped seasons with vigour index < 0.70. | yes | yes - model feature |
| `cropped_seasons` | int64 | count | 0 to 5 | Seasons with a crop. | yes | yes - model feature |
| `fallow_seasons` | int64 | count | 0 to 5 | Seasons left fallow (= 5 - cropped_seasons). | yes | yes - model feature |
| `crop_diversity_count` | int64 | count | 0 to 5 | Distinct crops grown over the five seasons. | yes | yes - model feature |
| `ndvi_imputed_seasons` | int64 | count | 0 to 5 | Seasons whose NDVI statistics were imputed due to cloud gaps. | yes | yes - model feature |
| `annual_rainfall_normal_mm` | float64 | mm | 300 to 1,500 | District annual normal rainfall (agro-climatic context). | no (indicative reference value) | yes - model feature |
| `rainfall_dev_mean_pct` | float64 | % | >= -100 | Mean seasonal rainfall deviation over five seasons. | yes | yes - model feature |
| `rainfall_dev_std_pct` | float64 | % | >= 0 | Std. dev. of seasonal rainfall deviation (historical weather variability). | yes | yes - model feature |
| `rainfall_dev_min_pct` | float64 | % | >= -100 | Worst seasonal rainfall deviation. | yes | yes - model feature |
| `tmax_mean_c` | float64 | deg C | 15 to 48 | Mean of seasonal mean maximum temperature. | yes | yes - model feature |
| `tmax_anomaly_std_c` | float64 | deg C | >= 0 | Std. dev. of seasonal temperature anomalies (temperature variability). | yes | yes - model feature |
| `heat_stress_days_mean` | float64 | days / season | 0 to 120 | Mean heat-stress days per season. | yes | yes - model feature |
| `drought_index_mean` | float64 | index | >= 0 | Mean seasonal drought index. | yes | yes - model feature |
| `drought_index_max` | float64 | index | >= drought_index_mean | Worst seasonal drought index (drought severity). | yes | yes - model feature |
| `drought_exposure_seasons` | int64 | count | 0 to 5 | Seasons with drought severity >= MODERATE (drought exposure). | yes | yes - model feature |
| `severe_drought_seasons` | int64 | count | 0 to 5, <= drought_exposure_seasons | Seasons with drought severity >= SEVERE. | yes | yes - model feature |
| `rainfall_imputed_seasons` | int64 | count | 0 to 5 | Seasons whose rainfall deviation was imputed (rain-gauge gaps). | yes | yes - model feature |
| `loan_amount_inr` | int64 | INR | > 0, rounded to 100 | Sanctioned amount = area x scale of finance x loan_to_sof_ratio. Known at sanction. | yes | yes - model feature |
| `loan_to_sof_ratio` | float64 | ratio | 0.30 to 1.80 | Sanctioned amount relative to scale of finance (leverage). Known at sanction. | yes | yes - model feature |
| `loan_amount_per_ha` | float64 | INR / ha | > 0 | loan_amount_inr / farm_area_ha. | yes | yes - model feature |
| `soil_type__alluvial` | int8 | 0/1 | 0 \| 1 | One-hot indicator: soil_type == ALLUVIAL. | yes | yes - model feature |
| `soil_type__black_cotton` | int8 | 0/1 | 0 \| 1 | One-hot indicator: soil_type == BLACK_COTTON. | yes | yes - model feature |
| `soil_type__red_laterite` | int8 | 0/1 | 0 \| 1 | One-hot indicator: soil_type == RED_LATERITE. | yes | yes - model feature |
| `soil_type__arid_sandy` | int8 | 0/1 | 0 \| 1 | One-hot indicator: soil_type == ARID_SANDY. | yes | yes - model feature |
| `irrigation_type__canal` | int8 | 0/1 | 0 \| 1 | One-hot indicator: irrigation_type == CANAL. | yes | yes - model feature |
| `irrigation_type__tubewell` | int8 | 0/1 | 0 \| 1 | One-hot indicator: irrigation_type == TUBEWELL. | yes | yes - model feature |
| `irrigation_type__open_well` | int8 | 0/1 | 0 \| 1 | One-hot indicator: irrigation_type == OPEN_WELL. | yes | yes - model feature |
| `irrigation_type__drip_sprinkler` | int8 | 0/1 | 0 \| 1 | One-hot indicator: irrigation_type == DRIP_SPRINKLER. | yes | yes - model feature |
| `irrigation_type__tank` | int8 | 0/1 | 0 \| 1 | One-hot indicator: irrigation_type == TANK. | yes | yes - model feature |
| `irrigation_type__none` | int8 | 0/1 | 0 \| 1 | One-hot indicator: irrigation_type == NONE. | yes | yes - model feature |
| `road_type__paved_all_weather` | int8 | 0/1 | 0 \| 1 | One-hot indicator: road_type == PAVED_ALL_WEATHER. | yes | yes - model feature |
| `road_type__gravel` | int8 | 0/1 | 0 \| 1 | One-hot indicator: road_type == GRAVEL. | yes | yes - model feature |
| `road_type__kuchcha` | int8 | 0/1 | 0 \| 1 | One-hot indicator: road_type == KUCHCHA. | yes | yes - model feature |
| `primary_crop__rice` | int8 | 0/1 | 0 \| 1 | One-hot indicator: primary_crop == RICE. | yes | yes - model feature |
| `primary_crop__wheat` | int8 | 0/1 | 0 \| 1 | One-hot indicator: primary_crop == WHEAT. | yes | yes - model feature |
| `primary_crop__cotton` | int8 | 0/1 | 0 \| 1 | One-hot indicator: primary_crop == COTTON. | yes | yes - model feature |
| `primary_crop__soybean` | int8 | 0/1 | 0 \| 1 | One-hot indicator: primary_crop == SOYBEAN. | yes | yes - model feature |
| `primary_crop__maize` | int8 | 0/1 | 0 \| 1 | One-hot indicator: primary_crop == MAIZE. | yes | yes - model feature |
| `primary_crop__groundnut` | int8 | 0/1 | 0 \| 1 | One-hot indicator: primary_crop == GROUNDNUT. | yes | yes - model feature |
| `primary_crop__pigeon_pea` | int8 | 0/1 | 0 \| 1 | One-hot indicator: primary_crop == PIGEON_PEA. | yes | yes - model feature |
| `primary_crop__pearl_millet` | int8 | 0/1 | 0 \| 1 | One-hot indicator: primary_crop == PEARL_MILLET. | yes | yes - model feature |
| `primary_crop__sorghum` | int8 | 0/1 | 0 \| 1 | One-hot indicator: primary_crop == SORGHUM. | yes | yes - model feature |
| `primary_crop__mustard` | int8 | 0/1 | 0 \| 1 | One-hot indicator: primary_crop == MUSTARD. | yes | yes - model feature |
| `primary_crop__chickpea` | int8 | 0/1 | 0 \| 1 | One-hot indicator: primary_crop == CHICKPEA. | yes | yes - model feature |
| `primary_crop__fallow` | int8 | 0/1 | 0 \| 1 | One-hot indicator: primary_crop == FALLOW. | yes | yes - model feature |
| `target_high_risk` | int8 | binary | 0 \| 1 | PROXY LABEL. 1 = max_days_past_due >= 90 or restructured (higher-risk synthetic outcome); 0 = lower-risk. | yes | target |
