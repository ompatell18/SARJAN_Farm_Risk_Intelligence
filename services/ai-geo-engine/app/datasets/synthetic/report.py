"""Dataset quality report (JSON + Markdown)."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from app.datasets.synthetic.generator import SyntheticDataset
from app.datasets.synthetic.validation import CheckResult, univariate_aucs


def _describe(df: pd.DataFrame, cols: list[str]) -> dict[str, dict[str, float]]:
    d = df[cols].describe().T[["mean", "std", "min", "50%", "max"]].round(4)
    d.columns = ["mean", "std", "min", "median", "max"]
    return {k: {kk: float(vv) for kk, vv in v.items()} for k, v in d.to_dict("index").items()}


def build_quality_report(ds: SyntheticDataset, checks: list[CheckResult]) -> dict:
    raw, interim, proc = ds.raw, ds.interim, ds.processed
    mf = proc["model_features"]
    y = mf[ds.target_column]
    n = len(raw["parcels"])
    nd, w, ch = raw["seasonal_ndvi"], raw["weather_seasonal"], raw["crop_history"]
    lo = raw["credit_outcomes"]

    by_state = (mf.assign(state=raw["parcels"]["state"].to_numpy()).groupby("state")[ds.target_column]
                .agg(["count", "mean"]).round(4))
    by_irr = mf.groupby("irrigation_available")[ds.target_column].mean().round(4)
    drought = interim["weather_drought_indicators"]["drought_exposure_seasons"]
    by_drought = mf.groupby(drought.to_numpy())[ds.target_column].agg(["count", "mean"]).round(4)
    aucs = univariate_aucs(ds)
    top_auc = dict(sorted(aucs.items(), key=lambda kv: -kv[1])[:10])

    return {
        "generated_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dataset_name": ds.config.dataset_name,
        "config": ds.config.to_dict(),
        "synthetic_notice": (
            "All records are synthetic. NDVI values are simulated satellite proxies, not Sentinel-2 observations. "
            "Credit outcomes are proxy labels and cannot establish real-world creditworthiness."
        ),
        "counts": {
            "parcels": n,
            "seasonal_records_per_table": len(ch),
            "seasonal_records_total": len(ch) + len(nd) + len(w),
            "seasons_per_parcel": int(len(ch) / n),
            "states": int(raw["parcels"]["state"].nunique()),
            "districts": int(raw["parcels"]["district"].nunique()),
            "villages": int(raw["parcels"]["village_code"].nunique()),
            "model_features": len(ds.feature_columns),
            "table_rows": {k: len(df) for k, (_, df) in ds.all_tables().items()},
        },
        "seasons": ds.seasons.assign(role=np.where(ds.seasons["is_history"], "history (exported)",
                                                   "outcome (internal only)"))
        [["season_index", "season_id", "season_type", "role"]].to_dict("records"),
        "target": {
            "definition": "1 = synthetic loan reached >= 90 days past due or was restructured within 12 months",
            "prevalence": round(float(y.mean()), 4),
            "positives": int(y.sum()),
            "negatives": int((1 - y).sum()),
            "restructured_share_of_positives": round(float(lo.loc[lo.target_high_risk == 1, "restructured_flag"].mean()), 4),
            "prevalence_by_state": {k: {"parcels": int(v["count"]), "prevalence": float(v["mean"])}
                                    for k, v in by_state.to_dict("index").items()},
            "prevalence_by_irrigation_available": {str(k): float(v) for k, v in by_irr.items()},
            "prevalence_by_drought_exposure_seasons": {str(k): {"parcels": int(v["count"]), "prevalence": float(v["mean"])}
                                                       for k, v in by_drought.to_dict("index").items()},
        },
        "learnability": {
            "observable_signal_auc_ceiling": round(float(roc_auc_score(y, ds.diagnostics["observable_logit"])), 4),
            "generator_probability_auc": round(float(roc_auc_score(y, ds.diagnostics["probability"])), 4),
            "max_univariate_auc": max(aucs.values()),
            "top_univariate_auc": top_auc,
            "interpretation": (
                "observable_signal_auc_ceiling is the AUC of the generator's own observable risk score; a model "
                "trained on the exported features should not be expected to exceed it materially. Values well "
                "above it would indicate leakage or overfitting."
            ),
        },
        "missing_values": {
            "raw_ndvi_seasons_missing": int(nd["ndvi_mean"].isna().sum()),
            "raw_ndvi_missing_pct": round(float(nd["ndvi_mean"].isna().mean() * 100), 3),
            "raw_rainfall_seasons_missing": int(w["rainfall_mm"].isna().sum()),
            "raw_rainfall_missing_pct": round(float(w["rainfall_mm"].isna().mean() * 100), 3),
            "fallow_seasons_structural_null_dates": int(ch["sowing_date"].isna().sum()),
            "interim_missing_cells": int(sum(df.isna().sum().sum() for df in interim.values())),
            "processed_missing_cells": int(mf.isna().sum().sum()),
        },
        "distributions": {
            "crop_type_share": ch["crop_type"].value_counts(normalize=True).round(4).to_dict(),
            "irrigation_type_share": raw["irrigation"]["irrigation_type"].value_counts(normalize=True).round(4).to_dict(),
            "drought_class_share": w["drought_severity_class"].value_counts(normalize=True).round(4).to_dict(),
            "vigour_class_share": ch["vigour_class"].value_counts(normalize=True).round(4).to_dict(),
            "road_type_share": raw["market_access"]["road_type"].value_counts(normalize=True).round(4).to_dict(),
            "parcels_by_state": raw["parcels"]["state"].value_counts().to_dict(),
        },
        "numeric_summary": {
            "parcels": _describe(raw["parcels"], ["latitude", "longitude", "farm_area_ha"]),
            "seasonal_ndvi": _describe(nd, ["ndvi_mean", "ndvi_min", "ndvi_max", "ndvi_std", "ndvi_obs_valid"]),
            "weather_seasonal": _describe(w, ["rainfall_mm", "rainfall_deviation_pct", "tmax_mean_c", "tmin_mean_c",
                                              "heat_stress_days", "drought_index"]),
            "irrigation": _describe(raw["irrigation"], ["irrigation_reliability", "irrigated_area_fraction",
                                                        "water_availability_index"]),
            "market_access": _describe(raw["market_access"], ["distance_to_market_km", "distance_to_paved_road_km",
                                                              "road_access_index", "market_access_index"]),
            "credit_outcomes": _describe(lo, ["loan_amount_inr", "loan_to_sof_ratio", "max_days_past_due"]),
            "agri_indicators": _describe(interim["agri_indicators"], [
                "ndvi_mean_5s", "ndvi_seasonal_std_5s", "ndvi_trend_slope", "vigour_mean_5s", "vigour_trend_slope",
                "crop_diversity_count"]),
            "weather_drought_indicators": _describe(interim["weather_drought_indicators"], [
                "rainfall_dev_std_pct", "drought_index_mean", "drought_exposure_seasons", "tmax_anomaly_std_c"]),
        },
        "checks": {
            "total": len(checks),
            "passed": sum(c.passed for c in checks),
            "failed": sum(not c.passed for c in checks),
            "results": [c.to_dict() for c in checks],
        },
    }


def quality_report_markdown(rep: dict) -> str:
    c, t, m, lrn = rep["counts"], rep["target"], rep["missing_values"], rep["learnability"]
    ck = rep["checks"]
    lines = [
        f"# Synthetic Dataset Quality Report - `{rep['dataset_name']}`",
        "",
        f"Generated {rep['generated_at_utc']} | seed `{rep['config']['seed']}` | "
        f"**{ck['passed']}/{ck['total']} checks passed**",
        "",
        f"> {rep['synthetic_notice']}",
        "",
        "## Size",
        "",
        "| Metric | Value |", "|---|---|",
        f"| Parcels | {c['parcels']:,} |",
        f"| Seasons per parcel | {c['seasons_per_parcel']} |",
        f"| Seasonal records per seasonal table | {c['seasonal_records_per_table']:,} |",
        f"| Seasonal records, all 3 seasonal tables | {c['seasonal_records_total']:,} |",
        f"| States / districts / villages | {c['states']} / {c['districts']} / {c['villages']} |",
        f"| Model features | {c['model_features']} |",
        "",
        "| Table | Rows |", "|---|---|",
        *[f"| `{k}` | {v:,} |" for k, v in c["table_rows"].items()],
        "",
        "## Seasons", "",
        "| # | Season | Type | Role |", "|---|---|---|---|",
        *[f"| {s['season_index']} | {s['season_id']} | {s['season_type']} | {s['role']} |" for s in rep["seasons"]],
        "",
        "## Target (proxy label)", "",
        f"*{t['definition']}*", "",
        f"- Prevalence: **{t['prevalence']:.2%}** ({t['positives']:,} positive / {t['negatives']:,} negative)",
        f"- Restructured share of positives: {t['restructured_share_of_positives']:.1%}",
        f"- Prevalence irrigated vs not: {t['prevalence_by_irrigation_available'].get('1', 0):.1%} vs "
        f"{t['prevalence_by_irrigation_available'].get('0', 0):.1%}",
        "",
        "| Drought-exposure seasons | Parcels | Prevalence |", "|---|---|---|",
        *[f"| {k} | {v['parcels']:,} | {v['prevalence']:.1%} |" for k, v in t["prevalence_by_drought_exposure_seasons"].items()],
        "",
        "| State | Parcels | Prevalence |", "|---|---|---|",
        *[f"| {k} | {v['parcels']:,} | {v['prevalence']:.1%} |" for k, v in t["prevalence_by_state"].items()],
        "",
        "## Learnability / leakage diagnostics", "",
        f"- Observable-signal AUC ceiling: **{lrn['observable_signal_auc_ceiling']:.3f}**",
        f"- Generator true-probability AUC: {lrn['generator_probability_auc']:.3f}",
        f"- Max single-feature AUC: {lrn['max_univariate_auc']:.3f}",
        f"- {lrn['interpretation']}",
        "",
        "| Feature | Univariate AUC |", "|---|---|",
        *[f"| `{k}` | {v:.3f} |" for k, v in lrn["top_univariate_auc"].items()],
        "",
        "## Missing values", "",
        f"- Raw seasonal NDVI missing (cloud gaps): {m['raw_ndvi_seasons_missing']:,} ({m['raw_ndvi_missing_pct']}%)"
        " - imputed in the interim layer",
        f"- Raw seasonal rainfall missing (gauge gaps): {m['raw_rainfall_seasons_missing']:,} "
        f"({m['raw_rainfall_missing_pct']}%) - imputed in the interim layer",
        f"- Structural null sowing/harvest dates (fallow seasons): {m['fallow_seasons_structural_null_dates']:,}",
        f"- Interim missing cells: {m['interim_missing_cells']} | Processed missing cells: {m['processed_missing_cells']}",
        "",
        "## Distributions", "",
    ]
    for name, dist in rep["distributions"].items():
        vals = ", ".join(f"{k} {v:.1%}" if isinstance(v, float) else f"{k} {v:,}" for k, v in dist.items())
        lines.append(f"- **{name}**: {vals}")
    lines += ["", "## Validation checks", "", "| Check | Category | Result | Detail |", "|---|---|---|---|"]
    for r in ck["results"]:
        lines.append(f"| `{r['name']}` | {r['category']} | {'PASS' if r['passed'] else '**FAIL**'} | "
                     f"{str(r['detail']).replace('|', '/')} |")
    lines.append("")
    return "\n".join(lines)
