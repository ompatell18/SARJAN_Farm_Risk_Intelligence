"""Model feature contract: the single source of truth for model inputs.

Prediction point
----------------
The model scores a parcel **at loan sanction review**: after the five history
seasons (Kharif 2021 – Kharif 2023) have been observed and the proposed loan
terms are known, but *before* the financed (outcome) season begins. Every model
feature is therefore either

* a parcel-level indicator aggregated from the five history seasons, or
* a static parcel / access attribute, or
* a loan term known at sanction (``loan_to_sof_ratio``, ``loan_amount_per_ha``).

Nothing from the outcome season, and no repayment information, is available.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.datasets.synthetic import reference as ref

TARGET = "target_high_risk"
ID_COLUMN = "parcel_id"

HISTORY = "history seasons 1-5 (observed before sanction)"
STATIC = "static parcel / access attribute (observed before sanction)"
SANCTION = "proposed loan term (known at sanction review)"

# Numeric model features, in model order, with their availability at the prediction point.
NUMERIC_FEATURES: dict[str, str] = {
    "irrigation_available": STATIC,
    "irrigation_reliability": STATIC,
    "irrigated_area_fraction": STATIC,
    "water_availability_index": HISTORY,
    "distance_to_market_km": STATIC,
    "distance_to_paved_road_km": STATIC,
    "road_access_index": STATIC,
    "market_access_index": STATIC,
    "ndvi_mean_5s": HISTORY,
    "ndvi_min_5s": HISTORY,
    "ndvi_max_5s": HISTORY,
    "ndvi_seasonal_std_5s": HISTORY,
    "ndvi_intra_season_std_mean": HISTORY,
    "ndvi_trend_slope": HISTORY,
    "vigour_mean_5s": HISTORY,
    "vigour_min_5s": HISTORY,
    "vigour_std_5s": HISTORY,
    "vigour_trend_slope": HISTORY,
    "poor_vigour_seasons": HISTORY,
    "cropped_seasons": HISTORY,
    "fallow_seasons": HISTORY,
    "crop_diversity_count": HISTORY,
    "rainfall_dev_mean_pct": HISTORY,
    "rainfall_dev_std_pct": HISTORY,
    "rainfall_dev_min_pct": HISTORY,
    "tmax_mean_c": HISTORY,
    "tmax_anomaly_std_c": HISTORY,
    "heat_stress_days_mean": HISTORY,
    "drought_index_mean": HISTORY,
    "drought_index_max": HISTORY,
    "drought_exposure_seasons": HISTORY,
    "severe_drought_seasons": HISTORY,
    "loan_to_sof_ratio": SANCTION,
    "loan_amount_per_ha": SANCTION,
}

# Categorical features (one-hot encoded as ``<name>__<category lower>``), in model order.
CATEGORICAL_FEATURES: dict[str, tuple[str, ...]] = {
    "soil_type": ref.SOIL_TYPES,
    "irrigation_type": ref.ALL_IRRIGATION_TYPES,
    "road_type": ref.ROAD_TYPES,
    "primary_crop": ref.ALL_CROP_CODES,
}
CATEGORICAL_AVAILABILITY: dict[str, str] = {
    "soil_type": STATIC, "irrigation_type": STATIC, "road_type": STATIC, "primary_crop": HISTORY,
}

# Columns present in the Phase 2 feature table that are deliberately NOT used, with the reason.
EXCLUDED_FEATURES: dict[str, str] = {
    "parcel_id": "identifier",
    "target_high_risk": "target",
    "farm_area_ha": "landholding size: no direct effect in label generation and correlates with socio-economic "
                    "status; kept only for the separate fairness assessment",
    "loan_amount_inr": "absolute amount scales with landholding size (fairness proxy); leverage is represented by "
                       "loan_to_sof_ratio and loan_amount_per_ha",
    "annual_rainfall_normal_mm": "constant within each district (a district identifier proxy); would not "
                                 "generalise to unseen districts",
    "ndvi_imputed_seasons": "data-quality artefact (cloud-gap count), not an agronomic risk factor",
    "rainfall_imputed_seasons": "data-quality artefact (rain-gauge gap count), not an agronomic risk factor",
}
# Regional observations: by Phase 2 design the drought index is a district-level (regional) measurement,
# so these features are constant within a district. They are allowed because they are time-varying
# observed weather exposures available at the prediction point (not static location codes such as the
# district's long-term rainfall normal). With few training districts they offer limited distinct values.
REGIONAL_FEATURES: frozenset[str] = frozenset({
    "drought_index_mean", "drought_index_max", "drought_exposure_seasons", "severe_drought_seasons",
})

# Fields that must never reach the model (outcome information or location identifiers).
FORBIDDEN_COLUMNS: frozenset[str] = frozenset({
    "parcel_id", "target_high_risk", "max_days_past_due", "restructured_flag", "sanction_season_id",
    "financed_crop", "loan_id", "state", "state_code", "district", "district_code", "village", "village_code",
    "agro_climatic_zone", "latitude", "longitude", "boundary_wkt", "nearest_market_id",
})


def one_hot_name(feature: str, category: str) -> str:
    return f"{feature}__{category.lower()}"


def model_feature_names() -> list[str]:
    names = list(NUMERIC_FEATURES)
    for feat, cats in CATEGORICAL_FEATURES.items():
        names += [one_hot_name(feat, c) for c in cats]
    return names


MODEL_FEATURES: list[str] = model_feature_names()
# one-hot column -> (categorical feature, category)
ONE_HOT_LOOKUP: dict[str, tuple[str, str]] = {
    one_hot_name(f, c): (f, c) for f, cats in CATEGORICAL_FEATURES.items() for c in cats
}


def availability(feature: str) -> str:
    if feature in NUMERIC_FEATURES:
        return NUMERIC_FEATURES[feature]
    if feature in ONE_HOT_LOOKUP:
        return CATEGORICAL_AVAILABILITY[ONE_HOT_LOOKUP[feature][0]]
    if feature in CATEGORICAL_FEATURES:
        return CATEGORICAL_AVAILABILITY[feature]
    raise KeyError(feature)


def encode_records(records: list[dict]) -> pd.DataFrame:
    """Encode API-style records (categoricals as strings) into the ordered model matrix."""
    rows = np.zeros((len(records), len(MODEL_FEATURES)), dtype=float)
    index = {name: i for i, name in enumerate(MODEL_FEATURES)}
    for r_i, rec in enumerate(records):
        for feat in NUMERIC_FEATURES:
            rows[r_i, index[feat]] = float(rec[feat])
        for feat, cats in CATEGORICAL_FEATURES.items():
            value = rec[feat]
            if value not in cats:
                raise ValueError(f"{feat}={value!r} is not one of {cats}")
            rows[r_i, index[one_hot_name(feat, value)]] = 1.0
    return pd.DataFrame(rows, columns=MODEL_FEATURES)


def decode_rows(df: pd.DataFrame) -> list[dict]:
    """Inverse of :func:`encode_records` for a processed feature table (used by tests and examples)."""
    out = []
    for row in df.to_dict("records"):
        rec = {f: row[f] for f in NUMERIC_FEATURES}
        rec["irrigation_available"] = bool(rec["irrigation_available"])
        for feat, cats in CATEGORICAL_FEATURES.items():
            active = [c for c in cats if row[one_hot_name(feat, c)] == 1]
            if len(active) != 1:
                raise ValueError(f"row has {len(active)} active categories for {feat}")
            rec[feat] = active[0]
        if ID_COLUMN in row:
            rec[ID_COLUMN] = row[ID_COLUMN]
        out.append(rec)
    return out


@dataclass(frozen=True)
class FeatureGroup:
    """A displayable feature: a numeric feature or a whole one-hot categorical group."""

    name: str
    columns: tuple[str, ...]
    categorical: bool


def feature_groups() -> list[FeatureGroup]:
    groups = [FeatureGroup(f, (f,), False) for f in NUMERIC_FEATURES]
    groups += [FeatureGroup(f, tuple(one_hot_name(f, c) for c in cats), True)
               for f, cats in CATEGORICAL_FEATURES.items()]
    return groups
