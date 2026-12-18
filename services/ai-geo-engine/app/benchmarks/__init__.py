"""Agricultural benchmark comparison, YES/NO findings, evidence quality and red flags.

This is decision-support information added to the assessment response. It does not approve or reject a loan
and must never be used as the sole basis for a credit decision; see the disclaimers emitted on every response.

Public API:

* :func:`build_benchmark_payload` - produces the four additive response blocks
  (``agricultural_benchmarks``, ``benchmark_findings``, ``evidence_quality``, ``red_flags``) from the engine's
  already-computed indicator sections, request context, parcel section and prediction/explainability.

* :data:`BENCHMARK_REGISTRY_VERSION` - version string stored on every benchmark row and on the payload.

Design rules enforced:

* Benchmarks come from :mod:`app.benchmarks.registry`, a single source of truth. Thresholds are never scattered
  through the codebase.
* Each benchmark carries ``source``, ``reference_period`` and an ``is_illustrative`` flag; the registry marks
  every synthetic-generator benchmark as illustrative. No real-world agronomic standard is ever labelled real.
* Missing data becomes an INSUFFICIENT finding, never a confirmed NO.
* YES/NO findings refer to the benchmark only, not to the loan decision.
"""

from __future__ import annotations

from app.benchmarks.engine import BENCHMARK_REGISTRY_VERSION, build_benchmark_payload

__all__ = ["BENCHMARK_REGISTRY_VERSION", "build_benchmark_payload"]
