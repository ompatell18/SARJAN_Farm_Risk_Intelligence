"""Persist a synthetic dataset to a layered directory (raw / interim / processed / reports)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd

from app.datasets.synthetic.dictionary import build_data_dictionary, data_dictionary_markdown
from app.datasets.synthetic.generator import SyntheticDataset
from app.datasets.synthetic.report import build_quality_report, quality_report_markdown
from app.datasets.synthetic.validation import CheckResult, table_hash, validate_dataset


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_table(df: pd.DataFrame, base: Path, formats: tuple[str, ...]) -> list[Path]:
    base.parent.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    if "parquet" in formats:
        p = base.with_suffix(".parquet")
        df.to_parquet(p, index=False, engine="pyarrow")
        paths.append(p)
    if "csv" in formats:
        p = base.with_suffix(".csv")
        df.to_csv(p, index=False, date_format="%Y-%m-%d", lineterminator="\n")
        paths.append(p)
    return paths


def write_dataset(ds: SyntheticDataset, output_root: Path | str, checks: list[CheckResult] | None = None,
                  check_reproducibility: bool = True) -> dict:
    """Write all tables, data dictionary, quality report and manifest. Returns the manifest."""
    out = Path(output_root) / ds.config.dataset_name
    formats = ds.config.formats
    files: dict[str, dict] = {}

    for name, (layer, df) in ds.all_tables().items():
        for path in _write_table(df, out / layer / name, formats):
            files[path.relative_to(out).as_posix()] = {
                "rows": len(df), "columns": len(df.columns), "sha256": _sha256_file(path)}

    reports = out / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    dd = build_data_dictionary(ds.all_tables())
    dd.to_csv(reports / "data_dictionary.csv", index=False, lineterminator="\n")
    (reports / "data_dictionary.md").write_text(data_dictionary_markdown(dd), encoding="utf-8")

    (out / "processed" / "feature_columns.json").write_text(
        json.dumps({"target": ds.target_column, "id": "parcel_id", "features": ds.feature_columns}, indent=2),
        encoding="utf-8")

    if checks is None:
        checks = validate_dataset(ds, check_reproducibility=check_reproducibility)
    rep = build_quality_report(ds, checks)
    (reports / "quality_report.json").write_text(json.dumps(rep, indent=2, default=str), encoding="utf-8")
    (reports / "quality_report.md").write_text(quality_report_markdown(rep), encoding="utf-8")

    manifest = {
        "dataset_name": ds.config.dataset_name,
        "generated_at_utc": rep["generated_at_utc"],
        "synthetic": True,
        "config": ds.config.to_dict(),
        "regenerate_command": (
            f"python -m app.datasets.synthetic --n-parcels {ds.config.n_parcels} --seed {ds.config.seed} "
            f"--target-prevalence {ds.config.target_prevalence} --name {ds.config.dataset_name}"
        ),
        "content_hashes": {name: table_hash(df) for name, (_, df) in ds.all_tables().items()},
        "files": files,
        "checks_passed": rep["checks"]["passed"],
        "checks_total": rep["checks"]["total"],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
