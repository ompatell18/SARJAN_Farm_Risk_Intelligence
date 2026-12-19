"""CLI: ``python -m app.training`` – train, compare, select and save the synthetic risk model.

Training is an explicit offline step; the FastAPI application only loads saved artifacts.
"""

from __future__ import annotations

import argparse
import logging
import sys

from app.core.config import resolve_service_path, settings
from app.core.logging import setup_logging
from app.training.pipeline import LeakageCheckError, TrainingConfig, train

logger = logging.getLogger("kshetrapal.training")


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    d = TrainingConfig()
    ap = argparse.ArgumentParser(description="Train the Kshetrapal synthetic farm-credit risk model.")
    ap.add_argument("--dataset-dir", default=settings.training_dataset_dir)
    ap.add_argument("--output-dir", default=settings.model_artifacts_dir)
    ap.add_argument("--split-seed", type=int, default=d.split_seed)
    ap.add_argument("--n-test-districts", type=int, default=d.n_test_districts)
    ap.add_argument("--n-validation-districts", type=int, default=d.n_validation_districts)
    ap.add_argument("--cv-folds", type=int, default=d.cv_folds)
    ap.add_argument("--random-seed", type=int, default=d.random_seed)
    ap.add_argument("--sensitivity-splits", type=int, default=d.sensitivity_splits)
    ap.add_argument("--fast", action="store_true", help="tiny hyper-parameter grids (smoke runs / tests)")
    args = ap.parse_args(argv)

    cfg = TrainingConfig(
        dataset_dir=str(resolve_service_path(args.dataset_dir)),
        output_dir=str(resolve_service_path(args.output_dir)),
        split_seed=args.split_seed, n_test_districts=args.n_test_districts,
        n_validation_districts=args.n_validation_districts, cv_folds=args.cv_folds,
        random_seed=args.random_seed, sensitivity_splits=args.sensitivity_splits, fast=args.fast,
        risk_band_medium_min=settings.risk_band_medium_min, risk_band_high_min=settings.risk_band_high_min,
    )
    try:
        result = train(cfg)
    except LeakageCheckError as exc:
        logger.error("Leakage / split-integrity check failed: %s", exc)
        return 2
    sel = result.metadata["metrics"]["selected"]
    logger.info("Selected model: %s (%s)", result.algorithm, result.model_version)
    for k in ("cv_out_of_fold_train", "validation", "test"):
        m = sel[k]
        logger.info("  %-22s n=%-5d ROC-AUC=%.4f PR-AUC=%.4f F1=%.4f", k, m["n"], m["roc_auc"], m["pr_auc"], m["f1"])
    logger.info("Artifacts: %s", result.artifact_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
