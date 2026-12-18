"""Automated data-quality validation of a generated synthetic dataset."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from app.datasets.synthetic import reference as ref
from app.datasets.synthetic.dictionary import FEATURE, spec_for
from app.datasets.synthetic.generator import SyntheticDataset, generate_dataset

N_HISTORY = 5
# Documented upper bounds for raw missingness (fraction of rows).
MAX_NDVI_MISSING_RATE = 0.05
LEAKAGE_COLUMNS = ("max_days_past_due", "restructured_flag", "target_high_risk", "sanction_season_id")
# Column-name tokens that would indicate personal, protected or demographic attributes.
PROTECTED_TOKENS = frozenset({"caste", "religion", "gender", "sex", "age", "ethnicity", "tribe", "community",
                              "name", "borrower", "aadhaar", "pan", "phone", "email", "marital", "disability",
                              "income", "dob", "birth"})
MAX_UNIVARIATE_AUC = 0.80
MAX_ABS_TARGET_CORR = 0.60
# Prevalence tolerance: max(MIN_PREVALENCE_TOLERANCE, 3.3 binomial standard errors).
MIN_PREVALENCE_TOLERANCE = 0.02


@dataclass
class CheckResult:
    name: str
    category: str
    passed: bool
    detail: str

    def to_dict(self) -> dict:
        return asdict(self)


def table_hash(df: pd.DataFrame) -> str:
    return hashlib.sha256(df.to_csv(index=False).encode("utf-8")).hexdigest()


def _polygon_area_m2(wkt: str) -> tuple[float, float, float, int, bool]:
    body = wkt[wkt.index("((") + 2: wkt.rindex("))")]
    pts = np.array([[float(v) for v in p.split()] for p in body.split(",")])
    closed = bool(np.allclose(pts[0], pts[-1]))
    lat0 = pts[:-1, 1].mean()
    x = (pts[:, 0]) * 111_320.0 * np.cos(np.radians(lat0))
    y = pts[:, 1] * 111_320.0
    area = 0.5 * abs(np.dot(x[:-1], y[1:]) - np.dot(x[1:], y[:-1]))
    return area, pts[:-1, 1].mean(), pts[:-1, 0].mean(), len(pts), closed


def _univariate_auc(y: np.ndarray, x: np.ndarray) -> float:
    if np.unique(x).size < 2:
        return 0.5
    auc = roc_auc_score(y, x)
    return float(max(auc, 1 - auc))


def auc_standard_error(auc: float, n_pos: int, n_neg: int) -> float:
    """Hanley & McNeil (1982) standard error of an AUC estimate."""
    q1, q2 = auc / (2 - auc), 2 * auc**2 / (1 + auc)
    var = (auc * (1 - auc) + (n_pos - 1) * (q1 - auc**2) + (n_neg - 1) * (q2 - auc**2)) / max(n_pos * n_neg, 1)
    return float(np.sqrt(max(var, 0.0)))


def univariate_aucs(ds: SyntheticDataset) -> dict[str, float]:
    mf = ds.processed["model_features"]
    y = mf[ds.target_column].to_numpy()
    return {c: round(_univariate_auc(y, mf[c].to_numpy(dtype=float)), 4) for c in ds.feature_columns}


def validate_dataset(ds: SyntheticDataset, check_reproducibility: bool = True) -> list[CheckResult]:
    results: list[CheckResult] = []

    def add(name: str, category: str, passed: bool, detail: str) -> None:
        results.append(CheckResult(name, category, bool(passed), detail))

    raw, interim, proc = ds.raw, ds.interim, ds.processed
    parcels = raw["parcels"]
    pids = parcels["parcel_id"]
    n = len(parcels)
    cfg = ds.config

    # 1. Unique parcel IDs -------------------------------------------------------
    add("parcel_count_matches_config", "uniqueness", n == cfg.n_parcels, f"{n} parcels (config {cfg.n_parcels})")
    add("unique_parcel_ids", "uniqueness", pids.is_unique, f"{pids.nunique()} unique of {n}")
    pid_set = set(pids)
    for name, df in (("irrigation", raw["irrigation"]), ("market_access", raw["market_access"]),
                     ("credit_outcomes", raw["credit_outcomes"]), ("agri_indicators", interim["agri_indicators"]),
                     ("weather_drought_indicators", interim["weather_drought_indicators"]),
                     ("model_features", proc["model_features"])):
        ok = df["parcel_id"].is_unique and set(df["parcel_id"]) == pid_set
        add(f"one_row_per_parcel[{name}]", "uniqueness", ok, f"{len(df)} rows, unique={df['parcel_id'].is_unique}")
    add("unique_loan_ids", "uniqueness", raw["credit_outcomes"]["loan_id"].is_unique, "one synthetic loan per parcel")

    # 2. Duplicate records --------------------------------------------------------
    add("no_duplicate_parcel_rows", "duplicates", not parcels.drop(columns="parcel_id").duplicated().any(),
        f"{int(parcels.drop(columns='parcel_id').duplicated().sum())} duplicate attribute rows")
    dup_xy = int(parcels.duplicated(["latitude", "longitude"]).sum())
    add("no_duplicate_coordinates", "duplicates", dup_xy == 0, f"{dup_xy} duplicate centroids")
    for name in ("crop_history", "seasonal_ndvi", "weather_seasonal"):
        df = raw[name]
        ok = df["record_id"].is_unique and not df.duplicated(["parcel_id", "season_index"]).any()
        add(f"no_duplicate_season_records[{name}]", "duplicates", ok, f"{len(df)} parcel-season rows")
    feats = proc["model_features"].drop(columns="parcel_id")
    add("no_duplicate_feature_rows", "duplicates", not feats.duplicated().any(),
        f"{int(feats.duplicated().sum())} duplicate model rows")

    # 3. Geography -----------------------------------------------------------------
    lat, lon = parcels["latitude"].to_numpy(), parcels["longitude"].to_numpy()
    in_india = ((lat >= ref.INDIA_LAT_RANGE[0]) & (lat <= ref.INDIA_LAT_RANGE[1])
                & (lon >= ref.INDIA_LON_RANGE[0]) & (lon <= ref.INDIA_LON_RANGE[1]))
    add("coordinates_within_india_bbox", "geography", in_india.all(),
        f"lat [{lat.min():.4f}, {lat.max():.4f}], lon [{lon.min():.4f}, {lon.max():.4f}]")
    prof = {d.district_code: d for d in ref.DISTRICTS}
    dc = parcels["district_code"].to_numpy()
    c_lat = np.array([prof[d].lat for d in dc])
    c_lon = np.array([prof[d].lon for d in dc])
    radius = np.array([prof[d].radius_deg for d in dc]) + 0.06
    dist_deg = np.hypot(lat - c_lat, (lon - c_lon) * np.cos(np.radians(c_lat)))
    add("coordinates_within_assigned_district", "geography", (dist_deg <= radius).all(),
        f"max offset {dist_deg.max():.3f} deg from district centroid")
    geo = [_polygon_area_m2(w) for w in parcels["boundary_wkt"]]
    area_err = np.abs(np.array([g[0] for g in geo]) / (parcels["farm_area_ha"].to_numpy() * 10_000) - 1)
    cen_off = np.hypot(np.array([g[1] for g in geo]) - lat, np.array([g[2] for g in geo]) - lon)
    poly_ok = all(g[3] == 5 and g[4] for g in geo) and parcels["boundary_wkt"].str.startswith("POLYGON((").all()
    add("boundary_polygons_valid", "geography", poly_ok and area_err.max() < 0.02 and cen_off.max() < 1e-4,
        f"max area error {area_err.max() * 100:.3f}%, max centroid offset {cen_off.max():.2e} deg")

    # 4. NDVI -------------------------------------------------------------------
    nd = raw["seasonal_ndvi"]
    obs = nd.dropna(subset=["ndvi_mean"])
    in_rng = all(obs[c].between(-1, 1).all() for c in ("ndvi_mean", "ndvi_min", "ndvi_max"))
    order_ok = ((obs["ndvi_min"] <= obs["ndvi_mean"] + 1e-9) & (obs["ndvi_mean"] <= obs["ndvi_max"] + 1e-9)).all()
    add("ndvi_values_in_valid_range", "ndvi", in_rng and (obs["ndvi_std"] >= 0).all(),
        f"seasonal mean NDVI [{obs['ndvi_mean'].min():.3f}, {obs['ndvi_mean'].max():.3f}], "
        f"max NDVI {obs['ndvi_max'].max():.3f}")
    add("ndvi_min_le_mean_le_max", "ndvi", order_ok, "ordering holds for every observed season")
    flag_ok = ((nd["ndvi_quality_flag"] == "OK") == nd["ndvi_mean"].notna()).all()
    add("ndvi_missing_only_when_insufficient_obs", "ndvi",
        flag_ok and (nd.loc[nd["ndvi_mean"].isna(), "ndvi_obs_valid"] < cfg.min_valid_ndvi_obs).all(),
        f"{int(nd['ndvi_mean'].isna().sum())} seasons below {cfg.min_valid_ndvi_obs} clear acquisitions")
    add("ndvi_tagged_as_synthetic_proxy", "ndvi", (nd["source"] == "SYNTHETIC_SATELLITE_PROXY").all(),
        "source column == SYNTHETIC_SATELLITE_PROXY")
    ch = raw["crop_history"]
    fallow_mean = nd.loc[ch["is_fallow"].to_numpy(), "ndvi_mean"].mean()
    crop_mean = nd.loc[~ch["is_fallow"].to_numpy(), "ndvi_mean"].mean()
    add("fallow_ndvi_below_cropped_ndvi", "ndvi", fallow_mean < crop_mean,
        f"fallow mean {fallow_mean:.3f} vs cropped mean {crop_mean:.3f}")

    # 5. Weather -------------------------------------------------------------------
    w = raw["weather_seasonal"]
    wr = w.dropna(subset=["rainfall_mm"])
    dev_calc = (wr["rainfall_mm"] / wr["rainfall_normal_mm"] - 1) * 100
    rain_ok = ((wr["rainfall_mm"] >= 0).all() and (w["rainfall_normal_mm"] > 0).all()
               and (wr["rainfall_deviation_pct"] >= -100).all()
               and np.allclose(dev_calc, wr["rainfall_deviation_pct"], atol=0.1)
               and (w["rainfall_mm"].isna() == w["rainfall_deviation_pct"].isna()).all())
    add("rainfall_valid_and_consistent", "weather", rain_ok,
        f"rainfall [{wr['rainfall_mm'].min():.1f}, {wr['rainfall_mm'].max():.1f}] mm")
    temp_ok = (w["tmax_mean_c"].between(15, 48).all() and w["tmin_mean_c"].between(0, 35).all()
               and (w["tmin_mean_c"] < w["tmax_mean_c"]).all() and w["heat_stress_days"].between(0, 120).all())
    add("temperature_valid", "weather", temp_ok,
        f"tmax [{w['tmax_mean_c'].min():.1f}, {w['tmax_mean_c'].max():.1f}] C, "
        f"tmin [{w['tmin_mean_c'].min():.1f}, {w['tmin_mean_c'].max():.1f}] C")
    cls_ok = (np.array(ref.DROUGHT_CLASSES)[w["drought_severity_level"].to_numpy()] == w["drought_severity_class"]).all()
    lvl_ok = (np.digitize(w["drought_index"], [0.5, 1.0, 1.5, 2.0]) == w["drought_severity_level"]).all()
    add("drought_fields_consistent", "weather", cls_ok and lvl_ok and (w["drought_index"] >= 0).all(),
        "class <-> level <-> index thresholds agree")
    add("water_availability_in_unit_interval", "weather", w["water_availability_index"].between(0, 1).all(),
        "seasonal water availability within [0, 1]")

    # 6. Irrigation -----------------------------------------------------------------
    irr = raw["irrigation"]
    none = irr["irrigation_type"] == ref.IRRIGATION_NONE
    irr_ok = (irr["irrigation_type"].isin(ref.ALL_IRRIGATION_TYPES).all()
              and ((~irr["irrigation_available"]) == none).all()
              and (irr.loc[none, ["irrigation_reliability", "irrigated_area_fraction"]] == 0).all().all()
              and irr["irrigation_reliability"].between(0, 1).all()
              and irr.loc[~none, "irrigated_area_fraction"].between(0.2, 1).all()
              and irr["water_availability_index"].between(0, 1).all())
    add("irrigation_fields_valid", "irrigation", irr_ok,
        f"{(~none).mean() * 100:.1f}% irrigated; types {sorted(irr['irrigation_type'].unique())}")

    # 7. Five-season completeness ---------------------------------------------------
    hist = ds.seasons[ds.seasons["is_history"]]
    expected = dict(zip(hist["season_index"], hist["season_id"], strict=True))
    for name in ("crop_history", "seasonal_ndvi", "weather_seasonal"):
        df = raw[name]
        per = df.groupby("parcel_id")["season_index"].agg(["count", "nunique", "min", "max"])
        ids_ok = (df["season_id"] == df["season_index"].map(expected)).all()
        ok = (len(per) == n and (per["count"] == N_HISTORY).all() and (per["nunique"] == N_HISTORY).all()
              and (per["min"] == 1).all() and (per["max"] == N_HISTORY).all() and ids_ok)
        add(f"five_season_completeness[{name}]", "completeness", ok, f"{len(df)} rows = {n} x {N_HISTORY}")

    # 8. Missing values --------------------------------------------------------------
    allowed_raw_nulls = {
        "crop_history": {"sowing_date", "harvest_date", "crop_vigour_index"},
        "seasonal_ndvi": {"ndvi_mean", "ndvi_min", "ndvi_max", "ndvi_std"},
        "weather_seasonal": {"rainfall_mm", "rainfall_deviation_pct"},
    }
    undocumented = []
    for name, df in raw.items():
        nulls = set(df.columns[df.isna().any()])
        extra = nulls - allowed_raw_nulls.get(name, set())
        undocumented += [f"{name}.{c}" for c in extra]
    add("raw_missing_only_in_documented_columns", "missing", not undocumented,
        "undocumented nulls: " + (", ".join(undocumented) if undocumented else "none"))
    fallow = ch["is_fallow"].to_numpy()
    struct_ok = (ch["sowing_date"].isna().to_numpy() == fallow).all() and (ch["harvest_date"].isna().to_numpy() == fallow).all()
    vig_null = ch["crop_vigour_index"].isna().to_numpy()
    vig_ok = (vig_null == (fallow | nd["ndvi_mean"].isna().to_numpy())).all()
    add("structural_nulls_match_fallow_and_cloud_gaps", "missing", struct_ok and vig_ok,
        f"{int(fallow.sum())} fallow seasons; vigour null {int(vig_null.sum())}")
    ndvi_rate = nd["ndvi_mean"].isna().mean()
    rain_rate = w["rainfall_mm"].isna().mean()
    add("raw_missing_rates_within_limits", "missing",
        ndvi_rate <= MAX_NDVI_MISSING_RATE and rain_rate <= cfg.rainfall_gap_rate * 2 + 0.005,
        f"NDVI {ndvi_rate * 100:.2f}% (limit {MAX_NDVI_MISSING_RATE * 100:.0f}%), rainfall {rain_rate * 100:.2f}%")
    for layer, group in (("interim", interim), ("processed", proc)):
        miss = {k: int(v.isna().sum().sum()) for k, v in group.items()}
        add(f"no_missing_values[{layer}]", "missing", sum(miss.values()) == 0, str(miss))
    numeric_inf = 0
    for _, df in ds.all_tables().values():
        num = df.select_dtypes("number")
        numeric_inf += int(np.isinf(num.to_numpy(dtype=float)).sum())
    add("no_infinite_numeric_values", "missing", numeric_inf == 0, f"{numeric_inf} infinite values")
    ndvi_imputed = interim["agri_indicators"]["ndvi_imputed_seasons"].sum()
    rain_imputed = interim["weather_drought_indicators"]["rainfall_imputed_seasons"].sum()
    add("imputation_counts_match_raw_gaps", "missing",
        ndvi_imputed == nd["ndvi_mean"].isna().sum() and rain_imputed == w["rainfall_mm"].isna().sum(),
        f"{int(ndvi_imputed)} NDVI and {int(rain_imputed)} rainfall season values imputed")

    # 9. Agricultural ranges -----------------------------------------------------------
    area_ok = parcels["farm_area_ha"].between(0.2, 25).all()
    dur_ok = True
    for code, prof_c in ref.CROPS.items():
        d = ch.loc[ch["crop_type"] == code, "crop_duration_days"]
        dur_ok &= d.between(*prof_c.duration_days).all()
    dur_ok &= (ch.loc[fallow, "crop_duration_days"] == 0).all()
    months = ch["sowing_date"].dt.month
    sow_ok = (months[ch["sowing_season"] == ref.KHARIF].dropna().isin(ref.SOWING_MONTHS[ref.KHARIF]).all()
              and months[ch["sowing_season"] == ref.RABI].dropna().isin(ref.SOWING_MONTHS[ref.RABI]).all())
    crops_ok = ch["crop_type"].isin(ref.ALL_CROP_CODES).all()
    rabi_rf = ch.merge(irr[["parcel_id", "irrigation_available"]], on="parcel_id")
    rabi_rf = rabi_rf[(rabi_rf["sowing_season"] == ref.RABI) & (~rabi_rf["irrigation_available"])]
    rf_ok = rabi_rf["crop_type"].map(lambda c: c == ref.FALLOW or ref.CROPS[c].rabi_rainfed_ok).all()
    add("agricultural_ranges_realistic", "agronomy", area_ok and dur_ok and sow_ok and crops_ok and rf_ok,
        f"area [{parcels['farm_area_ha'].min()}, {parcels['farm_area_ha'].max()}] ha; durations within crop ranges; "
        "sowing months valid; rainfed Rabi parcels grow only rainfed-capable crops")
    sow_m = ch["sowing_date"].to_numpy().reshape(n, N_HISTORY)
    har_m = ch["harvest_date"].to_numpy().reshape(n, N_HISTORY)
    last_harvest = har_m[:, 0].copy()
    overlaps = 0
    for s_i in range(1, N_HISTORY):
        cur = sow_m[:, s_i]
        both = ~np.isnat(cur) & ~np.isnat(last_harvest)
        overlaps += int((cur[both] <= last_harvest[both]).sum())
        last_harvest = np.where(np.isnat(har_m[:, s_i]), last_harvest, har_m[:, s_i])
    add("crop_seasons_do_not_overlap", "agronomy", overlaps == 0,
        f"{overlaps} seasons sown before the previous crop was harvested")
    mk = raw["market_access"]
    lo = raw["credit_outcomes"]
    mk_ok = (mk["distance_to_market_km"].between(0.5, 80).all() and mk["road_access_index"].between(0, 1).all()
             and mk["market_access_index"].between(0, 1).all() and mk["distance_to_paved_road_km"].between(0, 25).all())
    add("market_access_ranges_valid", "agronomy", mk_ok,
        f"market distance [{mk['distance_to_market_km'].min()}, {mk['distance_to_market_km'].max()}] km")
    add("loan_fields_valid", "agronomy",
        lo["loan_to_sof_ratio"].between(0.3, 1.8).all() and (lo["loan_amount_inr"] > 0).all()
        and (lo["financed_crop"] != ref.FALLOW).all(), "ratio within [0.3, 1.8]; positive amounts")

    # 10. Seasonal <-> aggregate consistency ----------------------------------------
    agri = interim["agri_indicators"].set_index("parcel_id").loc[pids]
    wx = interim["weather_drought_indicators"].set_index("parcel_id").loc[pids]
    clean = agri["ndvi_imputed_seasons"].to_numpy() == 0
    m = nd["ndvi_mean"].to_numpy().reshape(n, N_HISTORY)
    agg_ok = np.allclose(m[clean].mean(axis=1), agri["ndvi_mean_5s"].to_numpy()[clean], atol=1e-4)
    agg_ok &= bool(((agri["ndvi_min_5s"] <= agri["ndvi_mean_5s"]) & (agri["ndvi_mean_5s"] <= agri["ndvi_max_5s"])).all())
    agg_ok &= bool((agri["vigour_min_5s"] <= agri["vigour_mean_5s"] + 1e-9).all())
    agg_ok &= bool((agri["fallow_seasons"].to_numpy() == fallow.reshape(n, N_HISTORY).sum(axis=1)).all())
    agg_ok &= bool((agri["cropped_seasons"] + agri["fallow_seasons"] == N_HISTORY).all())
    lvl = w["drought_severity_level"].to_numpy().reshape(n, N_HISTORY)
    agg_ok &= bool((wx["drought_exposure_seasons"].to_numpy() == (lvl >= 2).sum(axis=1)).all())
    agg_ok &= bool((wx["severe_drought_seasons"] <= wx["drought_exposure_seasons"]).all())
    agg_ok &= bool((wx["drought_index_max"] >= wx["drought_index_mean"] - 1e-9).all())
    wai = w["water_availability_index"].to_numpy().reshape(n, N_HISTORY).mean(axis=1)
    agg_ok &= bool(np.allclose(wai, irr.set_index("parcel_id").loc[pids, "water_availability_index"], atol=1e-3))
    add("seasonal_and_aggregate_indicators_consistent", "consistency", agg_ok,
        "5-season NDVI/vigour/drought/fallow/water aggregates recomputed from seasonal rows")

    # 11. Target -----------------------------------------------------------------------
    y = lo["target_high_risk"]
    prev = float(y.mean())
    add("target_is_binary", "target", set(y.unique()) <= {0, 1}, f"values {sorted(y.unique().tolist())}")
    p0 = cfg.target_prevalence
    tol = max(MIN_PREVALENCE_TOLERANCE, 3.3 * float(np.sqrt(p0 * (1 - p0) / len(y))))
    add("target_prevalence_near_config", "target", abs(prev - p0) <= tol,
        f"prevalence {prev:.4f} (config {p0}, tolerance +/-{tol:.3f})")
    label_ok = (((lo["max_days_past_due"] >= 90) | lo["restructured_flag"]).astype(int) == y).all()
    add("target_matches_label_definition", "target", label_ok, "target == (max DPD >= 90) OR restructured")

    # 12. Leakage & fairness guards ---------------------------------------------------
    fc = ds.feature_columns
    add("no_outcome_columns_in_features", "leakage", not set(fc) & set(LEAKAGE_COLUMNS),
        f"{len(fc)} features; excluded {list(LEAKAGE_COLUMNS)}")
    non_feature = [c for c in fc if (spec := spec_for("model_features", c)) is None
                   or not spec.training.startswith("yes")]
    add("features_documented_as_trainable", "leakage", not non_feature,
        "undocumented/non-trainable: " + (", ".join(non_feature) if non_feature else "none"))
    mf = proc["model_features"]
    # Limits allow for sampling error (2 standard errors) so small datasets are not flagged by noise.
    corr = mf[fc].corrwith(mf[ds.target_column]).abs().fillna(0)
    corr_limit = MAX_ABS_TARGET_CORR + 2 / np.sqrt(len(mf))
    add("no_feature_highly_correlated_with_target", "leakage", corr.max() <= corr_limit,
        f"max |corr| {corr.max():.3f} ({corr.idxmax()}); limit {corr_limit:.3f}")
    aucs = univariate_aucs(ds)
    best = max(aucs, key=lambda k: aucs[k])
    n_pos = int(mf[ds.target_column].sum())
    auc_limit = MAX_UNIVARIATE_AUC + 2 * auc_standard_error(MAX_UNIVARIATE_AUC, n_pos, len(mf) - n_pos)
    add("no_single_feature_separates_target", "leakage", aucs[best] <= auc_limit,
        f"max univariate AUC {aucs[best]:.3f} ({best}); limit {auc_limit:.3f}")
    all_cols = [c.lower() for _, df in ds.all_tables().values() for c in df.columns]
    hits = sorted({c for c in all_cols if set(c.split("_")) & PROTECTED_TOKENS})
    add("no_protected_or_personal_attributes", "fairness", not hits,
        "matches: " + (", ".join(hits) if hits else "none (no personal, demographic or borrower identity fields)"))
    geo_in = [c for c in fc if c in ("state", "district", "village", "latitude", "longitude")]
    add("location_identifiers_excluded_from_features", "fairness", not geo_in, f"geo identifiers in features: {geo_in}")

    # 13. Reproducibility ---------------------------------------------------------------
    if check_reproducibility:
        again = generate_dataset(cfg)
        same = all(table_hash(df) == table_hash(again.all_tables()[k][1]) for k, (_, df) in ds.all_tables().items())
        add("reproducible_with_same_seed", "reproducibility", same, f"all tables identical for seed {cfg.seed}")
        from dataclasses import replace

        other = generate_dataset(replace(cfg, seed=cfg.seed + 1))
        differs = table_hash(other.raw["parcels"]) != table_hash(ds.raw["parcels"])
        add("different_seed_changes_data", "reproducibility", differs, f"seed {cfg.seed + 1} produces different data")
    return results


def assert_valid(results: list[CheckResult]) -> None:
    failed = [r for r in results if not r.passed]
    if failed:
        raise AssertionError("Dataset validation failed: " + "; ".join(f"{r.name}: {r.detail}" for r in failed))
