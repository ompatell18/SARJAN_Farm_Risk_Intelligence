"""CLI: ``python -m app.datasets.synthetic [--n-parcels N] [--seed S] ...``"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

from app.core.config import settings
from app.core.logging import setup_logging
from app.datasets.synthetic.config import SUPPORTED_FORMATS, SyntheticDatasetConfig
from app.datasets.synthetic.generator import generate_dataset
from app.datasets.synthetic.storage import write_dataset
from app.datasets.synthetic.validation import validate_dataset

logger = logging.getLogger("kshetrapal.synthetic")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    d = SyntheticDatasetConfig()
    ap = argparse.ArgumentParser(description="Generate the Kshetrapal synthetic agricultural dataset.")
    ap.add_argument("--n-parcels", type=int, default=d.n_parcels)
    ap.add_argument("--seed", type=int, default=d.seed)
    ap.add_argument("--target-prevalence", type=float, default=d.target_prevalence)
    ap.add_argument("--history-start-year", type=int, default=d.history_start_year)
    ap.add_argument("--name", default=d.dataset_name, help="dataset folder name under the output directory")
    ap.add_argument("--output-dir", default=settings.synthetic_data_dir)
    ap.add_argument("--formats", default=",".join(d.formats), help=f"comma-separated subset of {SUPPORTED_FORMATS}")
    ap.add_argument("--skip-reproducibility-check", action="store_true",
                    help="skip regenerating the dataset to prove determinism (faster for large sizes)")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    args = parse_args(argv)
    cfg = SyntheticDatasetConfig(
        n_parcels=args.n_parcels, seed=args.seed, target_prevalence=args.target_prevalence,
        history_start_year=args.history_start_year, dataset_name=args.name,
        formats=tuple(f.strip() for f in args.formats.split(",") if f.strip()),
    )
    t0 = time.perf_counter()
    ds = generate_dataset(cfg)
    logger.info("Generated %d parcels in %.2fs", len(ds.raw["parcels"]), time.perf_counter() - t0)
    checks = validate_dataset(ds, check_reproducibility=not args.skip_reproducibility_check)
    manifest = write_dataset(ds, Path(args.output_dir), checks=checks)
    failed = [c for c in checks if not c.passed]
    for c in failed:
        logger.error("FAILED %s: %s", c.name, c.detail)
    logger.info("Validation: %d/%d checks passed", len(checks) - len(failed), len(checks))
    logger.info("Dataset written to %s", (Path(args.output_dir) / cfg.dataset_name).resolve())
    logger.info("Files: %d | target prevalence %.4f", len(manifest["files"]),
                ds.raw["credit_outcomes"]["target_high_risk"].mean())
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
