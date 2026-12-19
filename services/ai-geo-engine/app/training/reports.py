"""Markdown model-evaluation / comparison report."""

from __future__ import annotations


def _f(v: object, digits: int = 3) -> str:
    if v is None:
        return "n/a"
    if isinstance(v, float):
        return f"{v:.{digits}f}"
    return str(v)


def _metric_rows(name: str, m: dict) -> str:
    cm = m["confusion_matrix"]
    cal = m["calibration"]
    return (f"| {name} | {m['n']} | {_f(m['prevalence'])} | {_f(m['roc_auc'])} | {_f(m['pr_auc'])} | "
            f"{_f(m['accuracy'])} | {_f(m['precision'])} | {_f(m['recall'])} | {_f(m['f1'])} | "
            f"{cm['tn']}/{cm['fp']}/{cm['fn']}/{cm['tp']} | {_f(cal['brier_score'])} | "
            f"{_f(cal['expected_calibration_error'])} | {_f(cal['calibration_slope'], 2)} |")


HEADER = ("| Model · split | n | Prevalence | ROC-AUC | PR-AUC | Accuracy | Precision | Recall | F1 | "
          "TN/FP/FN/TP | Brier | ECE | Cal. slope |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|")


def evaluation_markdown(meta: dict) -> str:
    comp = meta["metrics"]["comparison"]
    sel = meta["model_selection"]
    split = meta["split"]["summary"]
    sens_summary = meta["metrics"].get("split_sensitivity_analysis", {}).get("summary", {})
    sel_test_auc = meta["metrics"]["selected"]["test"]["roc_auc"]
    lines = [
        f"# Model Evaluation & Comparison – `{meta['model_version']}`",
        "",
        f"> {meta['synthetic_data_warning']}",
        "",
        f"Trained {meta['trained_at_utc']} on dataset `{meta['dataset']['dataset_name']}` "
        f"(model_features SHA-256 `{meta['dataset']['model_features_parquet_sha256'][:16]}…`).",
        "",
        f"**Prediction point:** {meta['prediction_point']}",
        "",
        f"**Target:** {meta['target_definition']}",
        "",
        "## Headline metric",
        "",
        "The headline generalisation KPI is the **mean test ROC-AUC across multiple district held-out splits**. A "
        "single district split is a noisy estimator (σ ≈ 0.04, range typically 0.67–0.80 across seeds) because only "
        "four districts land in the test set; averaging across many splits is the stable estimate of how the model "
        "generalises to unseen districts. The single fixed-seed split below is reported as a secondary point "
        "estimate. The achievable ceiling on this synthetic data (generator's own observable-feature AUC) is "
        "~0.74–0.80 depending on the split (see §Achievable-ceiling reference).",
        "",
    ]
    if sens_summary:
        sel_algo = sel["selected"]
        s = sens_summary.get(sel_algo, {})
        lines += [
            f"- **Selected model ({sel_algo}) – mean test ROC-AUC across "
            f"{len(meta['metrics']['split_sensitivity_analysis']['seeds'])} district splits: "
            f"{_f(s.get('mean'))}** (σ {_f(s.get('std'))}, range {_f(s.get('min'))}–{_f(s.get('max'))}).",
            f"- Fixed-seed split (secondary): test ROC-AUC {_f(sel_test_auc)}.",
            "",
        ]
    lines += [
        "## District split",
        "",
        "| Split | Districts | Parcels | Positives | Prevalence |",
        "|---|---|---|---|---|",
    ]
    for k in ("train", "validation", "test"):
        s = split[k]
        lines.append(f"| {k} | {s['district_count']}: {', '.join(s['districts'])} | {s['parcels']} | "
                     f"{s['positives']} | {_f(s['prevalence'])} |")
    lines += ["", f"Split seed {meta['split']['seed']}. {meta['split']['method']}", "",
              "## Metrics (threshold = F1-optimal on training out-of-fold predictions)", "", HEADER]
    for algo, a in comp.items():
        for k, label in (("cv_out_of_fold_train", "CV OOF (train districts)"), ("validation", "Validation"),
                         ("test", "Test")):
            lines.append(_metric_rows(f"{algo} · {label} (t={a['threshold']})", a["metrics"][k]))
    lines += [
        "",
        "Calibration slope ≈ 1 and ECE ≈ 0 indicate good calibration; Brier is compared with the no-skill value "
        "prevalence × (1 − prevalence).",
        "",
        "## Model selection",
        "",
        f"Rule: {sel['rule']}",
        "",
        "| Model | Validation ROC-AUC | Validation PR-AUC |",
        "|---|---|---|",
        *[f"| {a} | {_f(sel['validation_roc_auc'][a])} | {_f(sel['validation_pr_auc'][a])} |" for a in comp],
        "",
        f"**Selected: {sel['selected']}**",
        "",
        "## Tuned hyper-parameters (district-grouped CV on training districts)",
        "",
    ]
    for algo, a in comp.items():
        cv = a["cv"]
        lines.append(f"- **{algo}**: {a['best_params']} – mean fold AUC {cv['best']['mean_fold_auc']} "
                     f"(± {cv['best']['std_fold_auc']}), {cv['folds']} folds over districts {cv['fold_districts']}")
    lines += ["", "## Test districts – selected model", "", "| District | Parcels | Prevalence | Mean p | ROC-AUC |",
              "|---|---|---|---|---|"]
    for d, v in meta["metrics"]["test_per_district_selected"].items():
        lines.append(f"| {d} | {v['parcels']} | {_f(v['prevalence'])} | {_f(v['mean_predicted'])} | "
                     f"{_f(v['roc_auc'])} |")
    sens = meta["metrics"]["split_sensitivity_analysis"]
    if sens.get("summary"):
        lines += ["", "## Split-sensitivity analysis (reporting only)", "",
                  f"Test ROC-AUC over {len(sens['seeds'])} alternative district splits (fixed tuned "
                  "hyper-parameters, train+validation districts used for fitting). Not used for any decision.", "",
                  "| Model | Mean | Std | Min | Max |", "|---|---|---|---|---|"]
        for a, s in sens["summary"].items():
            lines.append(f"| {a} | {_f(s['mean'])} | {_f(s['std'])} | {_f(s['min'])} | {_f(s['max'])} |")
    gref = meta["metrics"].get("generator_reference_auc", {})
    if gref.get("available"):
        lines += ["", "## Achievable-ceiling reference (synthetic-data diagnostic)", "", gref["note"], "",
                  "| Split | Selected model ROC-AUC | Generator observable-score AUC | Generator true-probability AUC |",
                  "|---|---|---|---|"]
        sel_m = meta["metrics"]["selected"]
        model_auc = {"train": sel_m["cv_out_of_fold_train"]["roc_auc"], "validation": sel_m["validation"]["roc_auc"],
                     "test": sel_m["test"]["roc_auc"]}
        for k in ("train", "validation", "test"):
            lines.append(f"| {k}{' (CV OOF)' if k == 'train' else ''} | {_f(model_auc[k])} | "
                         f"{_f(gref[k]['observable_score_auc'])} | {_f(gref[k]['true_probability_auc'])} |")
    test = meta["metrics"]["selected"]["test"]
    lines += ["", "## Calibration – selected model, test districts", "",
              "| Bin | Count | Mean predicted | Observed rate |", "|---|---|---|---|"]
    for r in test["calibration"]["reliability_table"]:
        lines.append(f"| {r['bin']} | {r['count']} | {_f(r['mean_predicted'])} | {_f(r['observed_rate'])} |")
    lines += ["", "## Global SHAP importance (mean |SHAP|, test districts, top 15)", "",
              "| Feature | Mean abs SHAP (log-odds) |", "|---|---|"]
    for f, v in list(meta["shap"]["global_mean_abs_shap_test"].items())[:15]:
        lines.append(f"| `{f}` | {v:.4f} |")
    lines += ["", "## Leakage checks", "", "| Check | Result | Detail |", "|---|---|---|"]
    for c in meta["leakage_checks"]:
        lines.append(f"| `{c['name']}` | {'PASS' if c['passed'] else 'FAIL'} | {c['detail']} |")
    lines += ["", "## Excluded features", "", *[f"- `{k}` – {v}" for k, v in meta["excluded_features"].items()], ""]
    return "\n".join(lines)
