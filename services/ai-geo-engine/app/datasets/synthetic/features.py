"""Aggregation of raw seasonal records into parcel-level indicators and model features.

Missing-value handling (documented in the data dictionary):

* Seasonal NDVI statistics are missing in the raw layer when fewer than
  ``min_valid_ndvi_obs`` cloud-free acquisitions exist. They are imputed here with
  the median of the same district x season x crop, falling back to
  district x season, then season. ``ndvi_imputed_seasons`` counts imputed seasons.
* Crop vigour is *not applicable* for fallow seasons and is excluded from vigour
  aggregates (structural missingness, not imputed).
* Seasonal rainfall is missing in the raw layer for simulated rain-gauge gaps.
  The rainfall deviation is imputed with the district x season median;
  ``rainfall_imputed_seasons`` counts imputed seasons.
* The processed (model-ready) table contains no missing values.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.datasets.synthetic import reference as ref
from app.datasets.synthetic.config import SyntheticDatasetConfig

N_HISTORY = 5


def _impute_hierarchical(df: pd.DataFrame, value: str, levels: list[list[str]]) -> pd.Series:
    """Fill NaNs in ``value`` with group medians, trying each grouping level in order."""
    out = df[value].copy()
    for keys in levels:
        if not out.isna().any():
            break
        med = df.groupby(keys)[value].transform("median")
        out = out.fillna(med)
    return out


def _to_matrix(series: pd.Series, n: int) -> np.ndarray:
    return series.to_numpy(dtype=float).reshape(n, N_HISTORY)


def _ols_slope(values: np.ndarray, mask: np.ndarray) -> np.ndarray:
    n, s = values.shape
    x = np.broadcast_to(np.arange(1, s + 1, dtype=float), (n, s))
    cnt = mask.sum(axis=1)
    safe = np.where(cnt == 0, 1, cnt)
    xm = np.where(mask, x, 0).sum(axis=1) / safe
    ym = np.where(mask, values, 0).sum(axis=1) / safe
    dx = np.where(mask, x - xm[:, None], 0.0)
    dy = np.where(mask, values - ym[:, None], 0.0)
    sxx = (dx * dx).sum(axis=1)
    slope = (dx * dy).sum(axis=1) / np.where(sxx > 0, sxx, 1.0)
    return np.where((cnt >= 2) & (sxx > 0), slope, 0.0)


def build_indicator_tables(raw: dict[str, pd.DataFrame], cfg: SyntheticDatasetConfig) -> dict[str, pd.DataFrame]:
    parcels = raw["parcels"]
    n = len(parcels)
    order = {pid: i for i, pid in enumerate(parcels["parcel_id"])}
    district = parcels[["parcel_id", "district_code"]]

    # ── agricultural / NDVI indicators ────────────────────────────────────────
    s = (
        raw["seasonal_ndvi"]
        .merge(raw["crop_history"][["record_id", "crop_type", "crop_vigour_index", "is_fallow"]], on="record_id")
        .merge(district, on="parcel_id")
    )
    s = s.assign(_o=s["parcel_id"].map(order)).sort_values(["_o", "season_index"], kind="stable")
    levels = [["district_code", "season_index", "crop_type"], ["district_code", "season_index"], ["season_index"]]
    imputed = s["ndvi_mean"].isna().to_numpy()
    filled = {c: _impute_hierarchical(s, c, levels) for c in ("ndvi_mean", "ndvi_min", "ndvi_max", "ndvi_std")}
    cropped = ~s["is_fallow"].to_numpy(dtype=bool)
    vig_src = s.assign(crop_vigour_index=s["crop_vigour_index"].where(cropped))
    vig = _impute_hierarchical(vig_src[cropped], "crop_vigour_index", levels)
    vig_full = pd.Series(np.nan, index=s.index)
    vig_full.loc[vig.index] = vig

    mean_m = _to_matrix(filled["ndvi_mean"], n)
    min_m = _to_matrix(filled["ndvi_min"], n)
    max_m = _to_matrix(filled["ndvi_max"], n)
    std_m = _to_matrix(filled["ndvi_std"], n)
    vig_m = _to_matrix(vig_full, n)
    crop_mask = cropped.reshape(n, N_HISTORY)
    crops_m = s["crop_type"].to_numpy().reshape(n, N_HISTORY)

    n_cropped = crop_mask.sum(axis=1)
    with np.errstate(invalid="ignore"):
        vig_mean = np.where(n_cropped > 0, np.nansum(np.where(crop_mask, vig_m, 0), axis=1) / np.maximum(n_cropped, 1),
                            np.nan)
        vig_min = np.where(n_cropped > 0, np.min(np.where(crop_mask, vig_m, np.inf), axis=1), np.nan)
        dev = np.where(crop_mask, vig_m - vig_mean[:, None], 0.0)
        vig_std = np.where(n_cropped > 0, np.sqrt((dev**2).sum(axis=1) / np.maximum(n_cropped, 1)), np.nan)
    poor = (crop_mask & (vig_m < 0.70)).sum(axis=1)

    primary, diversity = [], []
    for row, msk in zip(crops_m, crop_mask, strict=True):
        grown = [c for c, m in zip(row, msk, strict=True) if m]
        diversity.append(len(set(grown)))
        if grown:
            counts = {c: grown.count(c) for c in dict.fromkeys(grown)}
            primary.append(max(counts, key=lambda c: counts[c]))
        else:
            primary.append(ref.FALLOW)

    agri = pd.DataFrame({
        "parcel_id": parcels["parcel_id"].to_numpy(),
        "ndvi_mean_5s": mean_m.mean(axis=1),
        "ndvi_min_5s": min_m.min(axis=1),
        "ndvi_max_5s": max_m.max(axis=1),
        "ndvi_seasonal_std_5s": mean_m.std(axis=1),
        "ndvi_intra_season_std_mean": std_m.mean(axis=1),
        "ndvi_trend_slope": _ols_slope(mean_m, np.ones_like(mean_m, dtype=bool)),
        "vigour_mean_5s": vig_mean,
        "vigour_min_5s": vig_min,
        "vigour_std_5s": vig_std,
        "vigour_trend_slope": _ols_slope(np.nan_to_num(vig_m), crop_mask),
        "poor_vigour_seasons": poor,
        "cropped_seasons": n_cropped,
        "fallow_seasons": N_HISTORY - n_cropped,
        "crop_diversity_count": np.array(diversity),
        "primary_crop": primary,
        "ndvi_imputed_seasons": imputed.reshape(n, N_HISTORY).sum(axis=1),
    })
    # Parcels with no cropped season in the history (rare): vigour from district median.
    no_crop = agri["vigour_mean_5s"].isna()
    if no_crop.any():
        d_med = agri.assign(d=parcels["district_code"]).groupby("d")["vigour_mean_5s"].transform("median")
        fill = d_med.fillna(agri["vigour_mean_5s"].median())
        agri.loc[no_crop, "vigour_mean_5s"] = fill[no_crop]
        agri.loc[no_crop, "vigour_min_5s"] = fill[no_crop]
        agri.loc[no_crop, "vigour_std_5s"] = 0.0
    float_cols = agri.select_dtypes("float").columns
    agri[float_cols] = agri[float_cols].round(5)

    # ── weather & drought indicators ──────────────────────────────────────────
    w = raw["weather_seasonal"].merge(district, on="parcel_id")
    w = w.assign(_o=w["parcel_id"].map(order)).sort_values(["_o", "season_index"], kind="stable")
    rain_missing = w["rainfall_deviation_pct"].isna().to_numpy()
    dev_f = _impute_hierarchical(w, "rainfall_deviation_pct", [["district_code", "season_index"], ["season_index"]])
    dev_m = _to_matrix(dev_f, n)
    annual = {d.district_code: d.annual_rainfall_mm for d in ref.DISTRICTS}
    lvl = w["drought_severity_level"].to_numpy().reshape(n, N_HISTORY)
    weather = pd.DataFrame({
        "parcel_id": parcels["parcel_id"].to_numpy(),
        "annual_rainfall_normal_mm": parcels["district_code"].map(annual).to_numpy(dtype=float),
        "rainfall_dev_mean_pct": dev_m.mean(axis=1),
        "rainfall_dev_std_pct": dev_m.std(axis=1),
        "rainfall_dev_min_pct": dev_m.min(axis=1),
        "tmax_mean_c": _to_matrix(w["tmax_mean_c"], n).mean(axis=1),
        "tmax_anomaly_std_c": _to_matrix(w["tmax_anomaly_c"], n).std(axis=1),
        "heat_stress_days_mean": _to_matrix(w["heat_stress_days"], n).mean(axis=1),
        "drought_index_mean": _to_matrix(w["drought_index"], n).mean(axis=1),
        "drought_index_max": _to_matrix(w["drought_index"], n).max(axis=1),
        "drought_exposure_seasons": (lvl >= 2).sum(axis=1),
        "severe_drought_seasons": (lvl >= 3).sum(axis=1),
        "rainfall_imputed_seasons": rain_missing.reshape(n, N_HISTORY).sum(axis=1),
    })
    float_cols = weather.select_dtypes("float").columns
    weather[float_cols] = weather[float_cols].round(4)
    return {"agri_indicators": agri, "weather_drought_indicators": weather}


ONE_HOT_SPECS: dict[str, tuple[str, ...]] = {
    "soil_type": ref.SOIL_TYPES,
    "irrigation_type": ref.ALL_IRRIGATION_TYPES,
    "road_type": ref.ROAD_TYPES,
    "primary_crop": ref.ALL_CROP_CODES,
}


def build_model_features(raw: dict[str, pd.DataFrame], interim: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, list[str]]:
    """Parcel-level, model-ready feature table (history-only features + target)."""
    p = raw["parcels"][["parcel_id", "farm_area_ha", "soil_type"]]
    irr = raw["irrigation"]
    mk = raw["market_access"].drop(columns=["nearest_market_id"])
    loans = raw["credit_outcomes"][["parcel_id", "loan_amount_inr", "loan_to_sof_ratio", "target_high_risk"]]

    df = (
        p.merge(irr, on="parcel_id", validate="1:1")
        .merge(mk, on="parcel_id", validate="1:1")
        .merge(interim["agri_indicators"], on="parcel_id", validate="1:1")
        .merge(interim["weather_drought_indicators"], on="parcel_id", validate="1:1")
        .merge(loans, on="parcel_id", validate="1:1")
    )
    df["irrigation_available"] = df["irrigation_available"].astype(np.int8)
    df["loan_amount_per_ha"] = (df["loan_amount_inr"] / df["farm_area_ha"]).round(2)

    for col, cats in ONE_HOT_SPECS.items():
        values = df[col].to_numpy()
        for cat in cats:
            df[f"{col}__{cat.lower()}"] = (values == cat).astype(np.int8)
        df = df.drop(columns=col)

    target = "target_high_risk"
    feature_cols = [c for c in df.columns if c not in ("parcel_id", target)]
    df = df[["parcel_id", *feature_cols, target]]
    return df, feature_cols
