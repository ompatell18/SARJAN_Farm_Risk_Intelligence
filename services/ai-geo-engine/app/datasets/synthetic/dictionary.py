"""Data dictionary for every column of every synthetic dataset table."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from app.datasets.synthetic.features import ONE_HOT_SPECS

# Model-training suitability labels.
FEATURE = "yes - model feature"
IDENTIFIER = "no - identifier / join key"
GEO_ID = "no - location identifier (excluded to avoid geographic redlining; agro-climatic signal enters via indicators)"
TARGET = "target"
LEAKAGE = "no - outcome information (target leakage)"
METADATA = "no - metadata / provenance"
SEASONAL = "indirect - seasonal raw input aggregated into parcel-level features"
FAIRNESS = "yes - with fairness review (correlates with landholding size)"


@dataclass(frozen=True)
class ColumnSpec:
    unit: str
    valid_range: str
    description: str
    training: str
    synthetic: str = "yes"


S = ColumnSpec

SPECS: dict[str, dict[str, ColumnSpec]] = {
    "parcels": {
        "parcel_id": S("-", "SYN-<state>-<district>-<6 digits>, unique", "Synthetic parcel identifier.", IDENTIFIER),
        "state": S("-", "one of 13 Indian states in reference table", "State containing the synthetic parcel (real name).", GEO_ID, "no (real place name)"),
        "state_code": S("-", "2-letter code", "Short state code used in identifiers.", GEO_ID, "no (real place code)"),
        "district": S("-", "one of 21 agricultural districts", "District containing the synthetic parcel (real name).", GEO_ID, "no (real place name)"),
        "district_code": S("-", "3-letter code", "Short district code used in identifiers.", GEO_ID, "no (synthetic code)"),
        "village": S("-", "synthetic toponym", "Synthetic village name built from generic name parts; any match with a real village is coincidental.", GEO_ID),
        "village_code": S("-", "<district>-V<3 digits>", "Unique synthetic village code within the district.", GEO_ID),
        "agro_climatic_zone": S("-", "categorical", "Indicative agro-climatic zone of the district.", GEO_ID, "no (indicative label)"),
        "latitude": S("decimal degrees (WGS84)", "6.5 to 37.5", "Parcel centroid latitude, sampled around a real district centroid.", GEO_ID),
        "longitude": S("decimal degrees (WGS84)", "68.0 to 97.5", "Parcel centroid longitude, sampled around a real district centroid.", GEO_ID),
        "farm_area_ha": S("hectares", "0.2 to 25", "Parcel area; log-normal around the district median landholding.", FAIRNESS),
        "soil_type": S("-", "ALLUVIAL | BLACK_COTTON | RED_LATERITE | ARID_SANDY", "Dominant soil group.", FEATURE),
        "boundary_wkt": S("WKT, EPSG:4326, lon lat", "closed 5-point POLYGON", "Rotated rectangular parcel boundary whose area equals farm_area_ha; load into PostGIS with ST_GeomFromText(boundary_wkt, 4326).", METADATA),
        "crs_epsg": S("-", "4326", "Coordinate reference system of latitude/longitude/boundary_wkt.", METADATA, "no"),
        "data_origin": S("-", "SYNTHETIC", "Provenance flag; always SYNTHETIC.", METADATA, "no"),
    },
    "crop_history": {
        "record_id": S("-", "<parcel_id>-S<1..5>, unique", "Parcel-season record key.", IDENTIFIER),
        "parcel_id": S("-", "FK -> parcels", "Parcel identifier.", IDENTIFIER),
        "season_index": S("-", "1 to 5", "Chronological season number (1 = oldest).", METADATA),
        "season_id": S("-", "KHARIF_YYYY | RABI_YYYY_YY", "Agricultural season identifier.", METADATA),
        "sowing_season": S("-", "KHARIF | RABI", "Sowing season type (Kharif = monsoon, Rabi = post-monsoon/winter).", SEASONAL),
        "agri_year": S("-", "YYYY-YY", "Agricultural year (July-June).", METADATA),
        "crop_type": S("-", "RICE, WHEAT, COTTON, SOYBEAN, MAIZE, GROUNDNUT, PIGEON_PEA, PEARL_MILLET, SORGHUM, MUSTARD, CHICKPEA, FALLOW", "Crop grown in the season; FALLOW = no crop sown (including Rabi seasons blocked by a late long-duration Kharif harvest).", SEASONAL),
        "is_fallow": S("boolean", "true/false", "True when no crop was grown.", SEASONAL),
        "sowing_date": S("date", "Jun-Jul (Kharif), Oct-Dec (Rabi); null if FALLOW", "Synthetic sowing date. Structurally missing for fallow seasons.", SEASONAL),
        "harvest_date": S("date", "sowing_date + crop_duration_days; null if FALLOW", "Synthetic harvest date. Structurally missing for fallow seasons.", SEASONAL),
        "crop_duration_days": S("days", "0 (FALLOW) or 70 to 180", "Sowing-to-harvest duration within the crop's agronomic range.", SEASONAL),
        "crop_vigour_index": S("ratio", "~0.25 to 1.35; null if FALLOW or NDVI unobserved", "Observed peak NDVI divided by the crop's reference healthy peak NDVI (relative canopy vigour).", SEASONAL),
        "vigour_class": S("-", "POOR (<0.70) | FAIR (<0.85) | GOOD (<1.00) | EXCELLENT | NOT_APPLICABLE | UNOBSERVED", "Banded crop vigour. NOT_APPLICABLE = fallow, UNOBSERVED = insufficient cloud-free NDVI.", SEASONAL),
    },
    "seasonal_ndvi": {
        "record_id": S("-", "<parcel_id>-S<1..5>", "Parcel-season record key.", IDENTIFIER),
        "parcel_id": S("-", "FK -> parcels", "Parcel identifier.", IDENTIFIER),
        "season_index": S("-", "1 to 5", "Chronological season number.", METADATA),
        "season_id": S("-", "KHARIF_YYYY | RABI_YYYY_YY", "Agricultural season identifier.", METADATA),
        "ndvi_obs_scheduled": S("count", "config (default 10)", "Simulated acquisitions per season before cloud masking.", METADATA),
        "ndvi_obs_valid": S("count", "0 to ndvi_obs_scheduled", "Cloud-free acquisitions retained.", SEASONAL),
        "cloud_masked_pct": S("%", "0 to 100", "Share of acquisitions removed by simulated cloud cover.", SEASONAL),
        "ndvi_mean": S("NDVI (unitless)", "-1 to 1 (realistic 0.05 to 0.85); null if < min valid obs", "Seasonal average NDVI of cloud-free acquisitions. SYNTHETIC SATELLITE PROXY, not Sentinel-2.", SEASONAL),
        "ndvi_min": S("NDVI", "-1 to 1; null if < min valid obs", "Seasonal minimum NDVI (synthetic proxy).", SEASONAL),
        "ndvi_max": S("NDVI", "-1 to 1 (<= 0.95); null if < min valid obs", "Seasonal maximum (peak) NDVI (synthetic proxy).", SEASONAL),
        "ndvi_std": S("NDVI", "0 to 1; null if < min valid obs", "Within-season NDVI standard deviation (phenological amplitude).", SEASONAL),
        "ndvi_quality_flag": S("-", "OK | INSUFFICIENT_CLEAR_OBS", "Whether enough cloud-free acquisitions exist to report NDVI statistics.", METADATA),
        "source": S("-", "SYNTHETIC_SATELLITE_PROXY", "Explicit provenance: simulated phenology curve, not an actual Sentinel-2 observation.", METADATA, "yes"),
    },
    "irrigation": {
        "parcel_id": S("-", "FK -> parcels", "Parcel identifier.", IDENTIFIER),
        "irrigation_available": S("boolean / 0-1", "true/false", "Parcel has an assured irrigation source.", FEATURE),
        "irrigation_type": S("-", "CANAL | TUBEWELL | OPEN_WELL | DRIP_SPRINKLER | TANK | NONE", "Primary irrigation source; NONE when not available.", FEATURE),
        "irrigation_reliability": S("fraction", "0 to 1 (0 if NONE)", "Share of crop water demand reliably met by the source (Beta-distributed by type).", FEATURE),
        "irrigated_area_fraction": S("fraction", "0 to 1 (0 if NONE, >=0.2 otherwise)", "Share of the parcel the source can irrigate.", FEATURE),
        "water_availability_index": S("index", "0 to 1", "Mean over the five history seasons of seasonal water availability (irrigation buffer, eroded by drought, topped up by rainfall adequacy).", FEATURE),
    },
    "weather_seasonal": {
        "record_id": S("-", "<parcel_id>-S<1..5>", "Parcel-season record key.", IDENTIFIER),
        "parcel_id": S("-", "FK -> parcels", "Parcel identifier.", IDENTIFIER),
        "season_index": S("-", "1 to 5", "Chronological season number.", METADATA),
        "season_id": S("-", "KHARIF_YYYY | RABI_YYYY_YY", "Agricultural season identifier.", METADATA),
        "rainfall_normal_mm": S("mm", "> 0", "District long-period-average rainfall for the season window.", SEASONAL),
        "rainfall_mm": S("mm", ">= 0; null for simulated rain-gauge gaps (~1%)", "Seasonal rainfall at the parcel.", SEASONAL),
        "rainfall_deviation_pct": S("%", ">= -100; null where rainfall_mm is null", "(rainfall_mm / rainfall_normal_mm - 1) x 100.", SEASONAL),
        "tmax_mean_c": S("deg C", "15 to 48", "Season-mean daily maximum temperature.", SEASONAL),
        "tmin_mean_c": S("deg C", "0 to 35, < tmax_mean_c", "Season-mean daily minimum temperature.", SEASONAL),
        "tmax_anomaly_c": S("deg C", "-5 to 6", "Deviation of tmax_mean_c from the district seasonal baseline.", SEASONAL),
        "heat_stress_days": S("days", "0 to 120", "Days above 35 C (Kharif) or 32 C (Rabi) during the season.", SEASONAL),
        "drought_index": S("index", ">= 0", "Regional drought index: max(0, -SPI-like rainfall z) + 0.3 x max(0, heat anomaly).", SEASONAL),
        "drought_severity_class": S("-", "NONE | MILD | MODERATE | SEVERE | EXTREME", "Banded drought_index (cuts 0.5, 1.0, 1.5, 2.0).", SEASONAL),
        "drought_severity_level": S("ordinal", "0 to 4", "Numeric form of drought_severity_class.", SEASONAL),
        "water_availability_index": S("index", "0 to 1", "Seasonal water availability from irrigation and rainfall adequacy.", SEASONAL),
    },
    "market_access": {
        "parcel_id": S("-", "FK -> parcels", "Parcel identifier.", IDENTIFIER),
        "nearest_market_id": S("-", "<district>-MKT<2 digits>", "Synthetic identifier of the nearest agricultural market (mandi).", IDENTIFIER),
        "distance_to_market_km": S("km", "0.5 to 80", "Road distance to the nearest agricultural market.", FEATURE),
        "road_type": S("-", "PAVED_ALL_WEATHER | GRAVEL | KUCHCHA", "Type of road connecting the parcel/village.", FEATURE),
        "distance_to_paved_road_km": S("km", "0 to 25", "Distance to the nearest all-weather paved road.", FEATURE),
        "road_access_index": S("index", "0 to 1", "Road accessibility proxy: road-type score x exp(-paved distance / 8 km).", FEATURE),
        "market_access_index": S("index", "0 to 1", "0.6 x exp(-market distance / 30 km) + 0.4 x road_access_index.", FEATURE),
    },
    "credit_outcomes": {
        "loan_id": S("-", "SYN-LN-<7 digits>, unique", "Synthetic loan identifier (one loan per parcel).", IDENTIFIER),
        "parcel_id": S("-", "FK -> parcels", "Parcel identifier.", IDENTIFIER),
        "loan_product": S("-", "KCC_CROP_LOAN_SYNTHETIC", "Synthetic seasonal crop-loan product.", METADATA),
        "sanction_season_id": S("-", "season after the 5-season history", "Season financed by the loan (outcome season). All features use only earlier seasons.", METADATA),
        "financed_crop": S("-", "crop code (never FALLOW)", "Crop declared for financing at sanction.", METADATA),
        "scale_of_finance_inr_ha": S("INR / ha", "28,000 to 70,000", "Indicative per-hectare scale of finance of the financed crop.", METADATA),
        "loan_amount_inr": S("INR", "> 0, rounded to 100", "Sanctioned amount = area x scale of finance x loan_to_sof_ratio. Known at sanction.", FEATURE),
        "loan_to_sof_ratio": S("ratio", "0.30 to 1.80", "Sanctioned amount relative to scale of finance (leverage). Known at sanction.", FEATURE),
        "tenure_months": S("months", "12", "Loan tenure.", METADATA),
        "observation_window_months": S("months", "12", "Performance window used to define the outcome.", METADATA),
        "max_days_past_due": S("days", "0 to 365", "Worst delinquency in the observation window.", LEAKAGE),
        "restructured_flag": S("boolean", "true/false", "Loan restructured (e.g. calamity relief) in the window.", LEAKAGE),
        "target_high_risk": S("binary", "0 | 1", "PROXY LABEL. 1 = max_days_past_due >= 90 or restructured (higher-risk synthetic outcome); 0 = lower-risk.", TARGET),
        "label_definition_version": S("-", "v1", "Version of the label definition.", METADATA),
    },
    "agri_indicators": {
        "parcel_id": S("-", "FK -> parcels", "Parcel identifier.", IDENTIFIER),
        "ndvi_mean_5s": S("NDVI", "0 to 1", "Mean of seasonal ndvi_mean over the five seasons (after imputation).", FEATURE),
        "ndvi_min_5s": S("NDVI", "0 to 1, <= ndvi_mean_5s", "Minimum of seasonal ndvi_min.", FEATURE),
        "ndvi_max_5s": S("NDVI", "0 to 1, >= ndvi_mean_5s", "Maximum of seasonal ndvi_max.", FEATURE),
        "ndvi_seasonal_std_5s": S("NDVI", ">= 0", "Std. dev. of the five seasonal NDVI means (inter-season NDVI variability).", FEATURE),
        "ndvi_intra_season_std_mean": S("NDVI", ">= 0", "Mean within-season NDVI std. dev. (canopy development amplitude).", FEATURE),
        "ndvi_trend_slope": S("NDVI / season", "~ -0.2 to 0.2", "OLS slope of seasonal NDVI mean vs season index (vegetation trend).", FEATURE),
        "vigour_mean_5s": S("ratio", "~0.3 to 1.3", "Mean crop vigour index over cropped seasons.", FEATURE),
        "vigour_min_5s": S("ratio", "<= vigour_mean_5s", "Worst crop vigour over cropped seasons.", FEATURE),
        "vigour_std_5s": S("ratio", ">= 0", "Std. dev. of crop vigour over cropped seasons (production stability).", FEATURE),
        "vigour_trend_slope": S("ratio / season", "~ -0.3 to 0.3", "OLS slope of crop vigour over cropped seasons (crop-mix-neutral vegetation trend).", FEATURE),
        "poor_vigour_seasons": S("count", "0 to 5", "Cropped seasons with vigour index < 0.70.", FEATURE),
        "cropped_seasons": S("count", "0 to 5", "Seasons with a crop.", FEATURE),
        "fallow_seasons": S("count", "0 to 5", "Seasons left fallow (= 5 - cropped_seasons).", FEATURE),
        "crop_diversity_count": S("count", "0 to 5", "Distinct crops grown over the five seasons.", FEATURE),
        "primary_crop": S("-", "crop code", "Most frequent crop over cropped seasons (earliest wins ties).", FEATURE),
        "ndvi_imputed_seasons": S("count", "0 to 5", "Seasons whose NDVI statistics were imputed due to cloud gaps.", FEATURE),
    },
    "weather_drought_indicators": {
        "parcel_id": S("-", "FK -> parcels", "Parcel identifier.", IDENTIFIER),
        "annual_rainfall_normal_mm": S("mm", "300 to 1,500", "District annual normal rainfall (agro-climatic context).", FEATURE, "no (indicative reference value)"),
        "rainfall_dev_mean_pct": S("%", ">= -100", "Mean seasonal rainfall deviation over five seasons.", FEATURE),
        "rainfall_dev_std_pct": S("%", ">= 0", "Std. dev. of seasonal rainfall deviation (historical weather variability).", FEATURE),
        "rainfall_dev_min_pct": S("%", ">= -100", "Worst seasonal rainfall deviation.", FEATURE),
        "tmax_mean_c": S("deg C", "15 to 48", "Mean of seasonal mean maximum temperature.", FEATURE),
        "tmax_anomaly_std_c": S("deg C", ">= 0", "Std. dev. of seasonal temperature anomalies (temperature variability).", FEATURE),
        "heat_stress_days_mean": S("days / season", "0 to 120", "Mean heat-stress days per season.", FEATURE),
        "drought_index_mean": S("index", ">= 0", "Mean seasonal drought index.", FEATURE),
        "drought_index_max": S("index", ">= drought_index_mean", "Worst seasonal drought index (drought severity).", FEATURE),
        "drought_exposure_seasons": S("count", "0 to 5", "Seasons with drought severity >= MODERATE (drought exposure).", FEATURE),
        "severe_drought_seasons": S("count", "0 to 5, <= drought_exposure_seasons", "Seasons with drought severity >= SEVERE.", FEATURE),
        "rainfall_imputed_seasons": S("count", "0 to 5", "Seasons whose rainfall deviation was imputed (rain-gauge gaps).", FEATURE),
    },
    "model_features": {
        "loan_amount_per_ha": S("INR / ha", "> 0", "loan_amount_inr / farm_area_ha.", FEATURE),
    },
}

TABLE_DESCRIPTIONS: dict[str, str] = {
    "parcels": "Raw synthetic parcel register (1 row per parcel).",
    "crop_history": "Raw five-season crop history (5 rows per parcel).",
    "seasonal_ndvi": "Raw five-season synthetic NDVI satellite proxies (5 rows per parcel).",
    "irrigation": "Raw irrigation attributes (1 row per parcel).",
    "weather_seasonal": "Raw five-season weather and drought records (5 rows per parcel).",
    "market_access": "Raw market and road accessibility (1 row per parcel).",
    "credit_outcomes": "Raw synthetic loan and proxy outcome labels (1 row per parcel).",
    "agri_indicators": "Interim parcel-level agricultural / NDVI indicators.",
    "weather_drought_indicators": "Interim parcel-level weather and drought indicators.",
    "model_features": "Processed model-ready table: history-only features + target (no missing values).",
}


def _lookup(column: str) -> ColumnSpec | None:
    for table in ("model_features", "irrigation", "market_access", "agri_indicators",
                  "weather_drought_indicators", "credit_outcomes", "parcels"):
        if column in SPECS[table]:
            return SPECS[table][column]
    for src, cats in ONE_HOT_SPECS.items():
        prefix = f"{src}__"
        if column.startswith(prefix) and column[len(prefix):].upper() in cats:
            return S("0/1", "0 | 1", f"One-hot indicator: {src} == {column[len(prefix):].upper()}.", FEATURE)
    return None


def spec_for(table: str, column: str) -> ColumnSpec | None:
    if column in SPECS.get(table, {}):
        return SPECS[table][column]
    if table == "model_features":
        return _lookup(column)
    return None


def build_data_dictionary(tables: dict[str, tuple[str, pd.DataFrame]]) -> pd.DataFrame:
    rows = []
    for name, (layer, df) in tables.items():
        for col in df.columns:
            spec = spec_for(name, col)
            if spec is None:
                raise KeyError(f"Column {name}.{col} is missing from the data dictionary")
            rows.append({
                "layer": layer,
                "table": name,
                "feature_name": col,
                "data_type": str(df[col].dtype),
                "unit": spec.unit,
                "valid_range": spec.valid_range,
                "description": spec.description,
                "synthetic": spec.synthetic,
                "model_training": spec.training,
            })
    return pd.DataFrame(rows)


def data_dictionary_markdown(dd: pd.DataFrame) -> str:
    lines = [
        "# Kshetrapal Synthetic Agricultural Dataset - Data Dictionary",
        "",
        "> **All records are synthetic.** NDVI values are simulated satellite proxies, not Sentinel-2",
        "> observations. Credit outcomes are proxy labels and cannot establish real-world creditworthiness.",
        "> District and state names are real places used only to anchor plausible agro-climatic conditions;",
        "> parcels, villages, measurements and loans are generated.",
        "",
        "Model-training column legend: `yes - model feature` columns appear in `processed/model_features`; ",
        "`target` is the proxy label; all other values explain why the column is excluded from training.",
        "",
    ]
    for table, grp in dd.groupby("table", sort=False):
        layer = grp["layer"].iloc[0]
        lines += [f"## `{layer}/{table}`", "", TABLE_DESCRIPTIONS.get(table, ""), "",
                  "| Feature | Type | Unit | Valid range | Description | Synthetic | Model training |",
                  "|---|---|---|---|---|---|---|"]
        for r in grp.itertuples(index=False):
            cells = [f"`{r.feature_name}`", r.data_type, r.unit, r.valid_range, r.description, r.synthetic,
                     r.model_training]
            lines.append("| " + " | ".join(str(c).replace("|", "\\|") for c in cells) + " |")
        lines.append("")
    return "\n".join(lines)
