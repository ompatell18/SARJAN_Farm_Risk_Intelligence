"""Offline fairness assessment by synthetic landholding-size band.

This module is deliberately separate from prediction logic: landholding size is
NOT a model feature and is NOT treated as a protected attribute. The analysis is a
diagnostic of how model errors distribute across farm-size groups in synthetic
data; it does not establish legal or regulatory fairness. No sensitive attribute
is inferred.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from app.scoring.feature_contract import TARGET

# Agricultural Census-style operational-holding classes (hectares, [lower, upper)).
LANDHOLDING_BANDS: tuple[tuple[str, float, float], ...] = (
    ("Marginal (<1 ha)", 0.0, 1.0),
    ("Small (1-2 ha)", 1.0, 2.0),
    ("Semi-medium (2-4 ha)", 2.0, 4.0),
    ("Medium (4-10 ha)", 4.0, 10.0),
    ("Large (>=10 ha)", 10.0, float("inf")),
)
MIN_GROUP_FOR_RATES = 30
MIN_GROUP_FOR_AUC = 50
MIN_CLASS_FOR_AUC = 10
# Minimum denominator for a rate to enter disparity comparisons (e.g. recall needs >= 10 positives).
MIN_DENOMINATOR = 10
# metric -> confusion-matrix cells forming its denominator
RATE_DENOMINATORS: dict[str, tuple[str, ...]] = {
    "recall": ("tp", "fn"), "false_negative_rate": ("tp", "fn"),
    "false_positive_rate": ("fp", "tn"), "precision": ("tp", "fp"),
}


def landholding_band(area_ha: pd.Series) -> pd.Series:
    labels = [b[0] for b in LANDHOLDING_BANDS]
    edges = [b[1] for b in LANDHOLDING_BANDS] + [float("inf")]
    return pd.cut(area_ha, bins=edges, labels=labels, right=False).astype(str)


def _rates(y: np.ndarray, pred: np.ndarray) -> dict:
    tp = int(((pred == 1) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    tn = int(((pred == 0) & (y == 0)).sum())

    def div(a: int, b: int) -> float | None:
        return round(a / b, 4) if b else None

    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": div(tp, tp + fp), "recall": div(tp, tp + fn),
            "false_positive_rate": div(fp, fp + tn), "false_negative_rate": div(fn, fn + tp),
            "selection_rate": round(float(pred.mean()), 4) if len(pred) else None}


def _group_metrics(g: pd.DataFrame, threshold: float, high_min: float) -> dict:
    y = g[TARGET].to_numpy().astype(int)
    p = g["predicted_probability"].to_numpy()
    pred = (p >= threshold).astype(int)
    n, pos = len(y), int(y.sum())
    notes = []
    auc = None
    if n >= MIN_GROUP_FOR_AUC and pos >= MIN_CLASS_FOR_AUC and (n - pos) >= MIN_CLASS_FOR_AUC:
        auc = round(float(roc_auc_score(y, p)), 4)
    else:
        notes.append(f"ROC-AUC not reported: needs >= {MIN_GROUP_FOR_AUC} parcels and >= {MIN_CLASS_FOR_AUC} "
                     f"of each class (has {n} parcels, {pos} positive)")
    sufficient = n >= MIN_GROUP_FOR_RATES
    if not sufficient:
        notes.append(f"Fewer than {MIN_GROUP_FOR_RATES} parcels: rates are unreliable and excluded from "
                     "disparity comparisons")
    rates = _rates(y, pred)
    unreliable = [m for m, cells in RATE_DENOMINATORS.items() if sum(rates[c] for c in cells) < MIN_DENOMINATOR]
    if unreliable and sufficient:
        notes.append(f"Denominator below {MIN_DENOMINATOR} for {', '.join(unreliable)}: those rates are shown but "
                     "excluded from disparity comparisons")
    return {
        "parcels": n,
        "positives": pos,
        "prevalence": round(float(y.mean()), 4) if n else None,
        "mean_predicted_probability": round(float(p.mean()), 4) if n else None,
        "roc_auc": auc,
        **rates,
        "unreliable_rates": unreliable,
        "high_band_rate": round(float((p >= high_min).mean()), 4) if n else None,
        "sufficient_sample": sufficient,
        "notes": notes,
    }


def fairness_assessment(frame: pd.DataFrame, metadata: dict, evaluated_on: str = "test districts") -> dict:
    """Assess error distribution by landholding band. ``frame`` needs farm_area_ha, target, predicted_probability."""
    threshold = float(metadata["classification_threshold"])
    high_min = float(metadata.get("risk_bands", {}).get("high_min", 0.30))
    df = frame.assign(landholding_band=landholding_band(frame["farm_area_ha"]))
    overall = _group_metrics(df, threshold, high_min)
    groups = {}
    for label, _, _ in LANDHOLDING_BANDS:
        g = df[df["landholding_band"] == label]
        groups[label] = _group_metrics(g, threshold, high_min)

    ok = {k: v for k, v in groups.items() if v["sufficient_sample"]}

    def spread(metric: str) -> dict | None:
        vals = {k: v[metric] for k, v in ok.items()
                if v[metric] is not None and metric not in v.get("unreliable_rates", [])}
        if len(vals) < 2:
            return None
        lo, hi = min(vals, key=vals.get), max(vals, key=vals.get)
        return {"min_group": lo, "min": vals[lo], "max_group": hi, "max": vals[hi],
                "difference": round(vals[hi] - vals[lo], 4),
                "ratio_min_over_max": round(vals[lo] / vals[hi], 4) if vals[hi] else None}

    disparities = {m: spread(m) for m in ("selection_rate", "false_positive_rate", "false_negative_rate",
                                          "precision", "recall", "roc_auc", "prevalence",
                                          "mean_predicted_probability")}
    flags = []
    sr = disparities["selection_rate"]
    if sr and sr["ratio_min_over_max"] is not None and sr["ratio_min_over_max"] < 0.8:
        flags.append(f"Selection-rate ratio {sr['ratio_min_over_max']:.2f} < 0.80 between {sr['min_group']} and "
                     f"{sr['max_group']} (informational four-fifths heuristic; prevalence also differs by group)")
    for m in ("false_positive_rate", "false_negative_rate"):
        d = disparities[m]
        if d and d["difference"] > 0.10:
            flags.append(f"{m.replace('_', ' ').title()} differs by {d['difference']:.2f} between {d['min_group']} "
                         f"and {d['max_group']}")
    insufficient = [k for k, v in groups.items() if not v["sufficient_sample"]]
    return {
        "evaluated_on": evaluated_on,
        "model_version": metadata["model_version"],
        "classification_threshold": threshold,
        "high_band_min_probability": high_min,
        "grouping": "Synthetic landholding-size band from farm_area_ha (not a model feature; not a protected "
                    "attribute)",
        "bands": [{"label": b[0], "min_ha": b[1], "max_ha": None if b[2] == float("inf") else b[2]}
                  for b in LANDHOLDING_BANDS],
        "overall": overall,
        "groups": groups,
        "disparities": disparities,
        "flags": flags,
        "summary": {
            "evaluated_on": evaluated_on,
            "groups_with_sufficient_sample": list(ok),
            "groups_with_insufficient_sample": insufficient,
            "flags": flags,
            "selection_rate_ratio": sr["ratio_min_over_max"] if sr else None,
            "fpr_difference": disparities["false_positive_rate"]["difference"]
            if disparities["false_positive_rate"] else None,
            "fnr_difference": disparities["false_negative_rate"]["difference"]
            if disparities["false_negative_rate"] else None,
        },
        "limitations": [
            "Synthetic data and proxy labels: results describe this model on generated data only.",
            "Landholding size is used as an analysis grouping, not as a protected attribute; this analysis does "
            "not establish legal or regulatory fairness and no sensitive attributes are inferred.",
            "Held-out test set covers only a few districts; group results mix landholding and district effects "
            "(district outcome shocks differ).",
            f"Groups under {MIN_GROUP_FOR_RATES} parcels are reported but excluded from disparity comparisons; "
            f"ROC-AUC needs >= {MIN_GROUP_FOR_AUC} parcels and >= {MIN_CLASS_FOR_AUC} per class; individual rates "
            f"need a denominator >= {MIN_DENOMINATOR} (e.g. recall/FNR need >= {MIN_DENOMINATOR} positives).",
            "Differences in selection rate partly reflect different observed prevalence across groups.",
        ],
    }


def fairness_markdown(rep: dict, metadata: dict) -> str:
    text = _fairness_section(rep, metadata, primary=True)
    if rep.get("secondary_heldout"):
        text += "\n" + _fairness_section(rep["secondary_heldout"], metadata, primary=False)
    return text


def _fairness_section(rep: dict, metadata: dict, primary: bool) -> str:
    def f(v: object) -> str:
        if v is None:
            return "n/a"
        return f"{v:.3f}" if isinstance(v, float) else str(v)

    lines = [
        f"# Fairness Assessment – Landholding-Size Bands (`{rep['model_version']}`)" if primary else
        "# Secondary assessment – all held-out districts (larger groups; validation districts were used for "
        "model selection)",
        "",
        f"> {metadata['synthetic_data_warning']}" if primary else "",
        "",
        f"Evaluated on: **{rep['evaluated_on']}** · classification threshold {rep['classification_threshold']} · "
        f"High band at p >= {rep['high_band_min_probability']}",
        "",
        rep["grouping"] + ".",
        "",
        "| Band | Parcels | Positives | Prevalence | Mean p | ROC-AUC | Precision | Recall | FPR | FNR | "
        "Selection rate | High-band rate |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for label, g in [("**Overall**", rep["overall"]), *rep["groups"].items()]:
        lines.append(f"| {label}{'' if g['sufficient_sample'] else ' ⚠'} | {g['parcels']} | {g['positives']} | "
                     f"{f(g['prevalence'])} | {f(g['mean_predicted_probability'])} | {f(g['roc_auc'])} | "
                     f"{f(g['precision'])} | {f(g['recall'])} | {f(g['false_positive_rate'])} | "
                     f"{f(g['false_negative_rate'])} | {f(g['selection_rate'])} | {f(g['high_band_rate'])} |")
    lines += ["", "⚠ = fewer than 30 parcels; excluded from disparity comparisons. Rates with a denominator below "
              f"{MIN_DENOMINATOR} are also excluded (see group notes).", "", "## Disparities",
              "", "| Metric | Lowest group | Value | Highest group | Value | Difference | Ratio |",
              "|---|---|---|---|---|---|---|"]
    for m, d in rep["disparities"].items():
        if d:
            lines.append(f"| {m} | {d['min_group']} | {f(d['min'])} | {d['max_group']} | {f(d['max'])} | "
                         f"{f(d['difference'])} | {f(d['ratio_min_over_max'])} |")
    lines += ["", "## Flags", ""]
    lines += [f"- {x}" for x in rep["flags"]] or ["- None raised by the configured heuristics."]
    lines += ["", "## Group notes", ""]
    for label, g in rep["groups"].items():
        for n in g["notes"]:
            lines.append(f"- **{label}**: {n}")
    if primary:
        lines += ["", "## Limitations", ""] + [f"- {x}" for x in rep["limitations"]]
    lines.append("")
    return "\n".join(lines)
