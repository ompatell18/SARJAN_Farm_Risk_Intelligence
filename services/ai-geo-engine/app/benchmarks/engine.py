"""Benchmark comparison engine.

Produces four additive blocks on the assessment response:

* ``agricultural_benchmarks`` - a comparison row per benchmark (observed vs expected, deviation, status, source,
  illustrative flag);
* ``benchmark_findings``       - a YES / NO / INSUFFICIENT finding per benchmark with a plain-language reason;
* ``evidence_quality``         - overall data-quality score (0-100) + classification + factor breakdown;
* ``red_flags``                - prioritised deficiency list with severity, observation, expected, reason and
                                  recommended follow-up.

Every rule the engine applies is documented in ``docs/11-agricultural-intelligence/`` and in the registry
module. No value is invented: when a benchmark's source value is missing in the engine output, the
corresponding comparison is marked ``INSUFFICIENT`` rather than defaulted.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, Literal

from app.benchmarks.registry import (
    BASE_BENCHMARKS,
    BENCHMARK_REGISTRY_VERSION,
    Benchmark,
    Severity,
    crop_adjusted_ndvi_peak,
    district_rainfall_band_pct,
)

__all__ = ["BENCHMARK_REGISTRY_VERSION", "build_benchmark_payload"]

Status = Literal["MEETS", "ABOVE", "BELOW", "REQUIRES_ATTENTION", "INSUFFICIENT_DATA"]
Finding = Literal["YES", "NO", "INSUFFICIENT_EVIDENCE"]


# ── Public entry point ────────────────────────────────────────────────────────


def build_benchmark_payload(
    indicator_sections: dict[str, Any],
    parcel: dict[str, Any] | None,
    request_context: dict[str, Any],
    prediction: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the four-block agricultural-intelligence payload.

    ``indicator_sections`` is the dict produced by :meth:`FarmAssessmentService._indicator_sections` (keys
    like ``seasonal_ndvi``, ``rainfall_drought``, ``irrigation``, …).

    ``request_context`` carries whatever we know about the sanction: ``financed_crop``, ``financed_season``,
    ``district_code``, ``state``, ``uses_synthetic_data``. Missing values are tolerated.
    """
    crop = request_context.get("financed_crop")
    district_code = (parcel or {}).get("district_code") or request_context.get("district_code")
    primary_crop_inferred = _section(indicator_sections, "crop_vegetation_health").get("primary_crop")
    comparison_crop = crop or primary_crop_inferred

    rows: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    for bench in BASE_BENCHMARKS:
        observed, present = _lookup_observed(indicator_sections, bench)
        acceptable = _contextualise(bench, comparison_crop, district_code)
        row = _compare(bench, observed, present, acceptable)
        row["crop_context"] = comparison_crop
        row["district_code"] = district_code
        rows.append(row)
        findings.append(_finding_from(row))

    evidence = _evidence_quality(indicator_sections, rows, request_context)
    red_flags = _red_flags(rows)

    summary = {
        "total": len(rows),
        "meets": sum(1 for r in rows if r["status"] == "MEETS"),
        "above": sum(1 for r in rows if r["status"] == "ABOVE"),
        "below": sum(1 for r in rows if r["status"] == "BELOW"),
        "requires_attention": sum(1 for r in rows if r["status"] == "REQUIRES_ATTENTION"),
        "insufficient": sum(1 for r in rows if r["status"] == "INSUFFICIENT_DATA"),
        "critical_or_high_red_flags": sum(1 for f in red_flags if f["severity"] in ("critical", "high")),
    }

    return {
        "registry_version": BENCHMARK_REGISTRY_VERSION,
        "comparison_crop": comparison_crop,
        "district_code": district_code,
        "summary": summary,
        "benchmarks": rows,
        "findings": findings,
        "evidence_quality": evidence,
        "red_flags": red_flags,
        "disclaimer": (
            "Benchmark findings describe agricultural evidence only. They are not a loan decision; the "
            "authorised officer makes that decision."
        ),
    }


# ── Lookup and contextualisation ──────────────────────────────────────────────


def _section(sections: dict[str, Any], key: str) -> dict[str, Any]:
    s = sections.get(key)
    if not isinstance(s, dict):
        return {}
    return s


def _lookup_observed(sections: dict[str, Any], bench: Benchmark) -> tuple[Any, bool]:
    """Return (value, present). ``present`` is False when the key is missing or the value is None."""
    sec = _section(sections, bench.section)
    values = sec.get("values") or {}
    if bench.value_key not in values:
        return None, False
    v = values[bench.value_key]
    if v is None:
        return None, False
    return v, True


def _contextualise(bench: Benchmark, crop: str | None,
                   district_code: str | None) -> tuple[float | None, float | None]:
    if bench.indicator_id == "ndvi_peak":
        override = crop_adjusted_ndvi_peak(crop)
        if override:
            return override
    if bench.indicator_id == "rainfall_deviation":
        override = district_rainfall_band_pct(district_code)
        if override:
            return override
    return bench.acceptable


# ── Comparison ────────────────────────────────────────────────────────────────


def _compare(bench: Benchmark, observed: Any, present: bool,
             acceptable: tuple[float | None, float | None]) -> dict[str, Any]:
    base: dict[str, Any] = {
        "indicator_id": bench.indicator_id,
        "label": bench.label,
        "section": bench.section,
        "value_key": bench.value_key,
        "unit": bench.unit,
        "op": bench.op,
        "higher_is": bench.higher_is,
        "observed_value": observed,
        "expected_range": {"low": acceptable[0], "high": acceptable[1]},
        "source": {
            "id": bench.source.id,
            "description": bench.source.description,
            "is_illustrative": bench.source.is_illustrative,
            "reference_period": bench.source.reference_period,
        },
        "note": bench.note,
        "registry_version": BENCHMARK_REGISTRY_VERSION,
    }
    if not present:
        return {**base, "status": "INSUFFICIENT_DATA", "severity": "informational",
                "deviation": None, "deviation_pct": None,
                "reason": "Observation is not available for this parcel."}

    if bench.op == "is_true":
        meets = bool(observed)
        return {**base, "status": "MEETS" if meets else "BELOW",
                "severity": "informational" if meets else _severity_for_boolean(bench),
                "deviation": None, "deviation_pct": None,
                "reason": _boolean_reason(bench, meets)}

    try:
        numeric = float(observed)
    except (TypeError, ValueError):
        return {**base, "status": "INSUFFICIENT_DATA", "severity": "informational",
                "deviation": None, "deviation_pct": None,
                "reason": f"Observed value {observed!r} is not numeric."}

    low, high = acceptable
    deviation, deviation_pct, side = _signed_deviation(numeric, low, high)
    inside = (low is None or numeric >= low) and (high is None or numeric <= high)
    if inside:
        return {**base, "status": "MEETS", "severity": "informational",
                "deviation": 0.0, "deviation_pct": 0.0,
                "reason": _meets_reason(bench, numeric, acceptable)}

    status = _classify_outside(bench, side)
    severity = _severity_for(bench, deviation_pct)
    return {**base, "status": status, "severity": severity,
            "deviation": round(deviation, 4),
            "deviation_pct": round(deviation_pct * 100, 1) if deviation_pct is not None else None,
            "reason": _outside_reason(bench, numeric, acceptable, side, severity)}


def _signed_deviation(value: float, low: float | None,
                      high: float | None) -> tuple[float, float | None, Literal["below", "above", "inside"]]:
    """Returns (abs_deviation, fractional_deviation_from_nearer_bound, which side)."""
    if low is not None and value < low:
        dev = low - value
        pct = dev / max(abs(low), 1e-9) if low != 0 else None
        return dev, pct, "below"
    if high is not None and value > high:
        dev = value - high
        pct = dev / max(abs(high), 1e-9) if high != 0 else None
        return dev, pct, "above"
    return 0.0, 0.0, "inside"


def _classify_outside(bench: Benchmark, side: str) -> Status:
    if bench.op == "in_range":
        return "REQUIRES_ATTENTION"
    if bench.op == "at_least":
        return "BELOW"
    if bench.op == "at_most":
        # for a "higher_is_worse" measure, being above threshold is a BELOW-benchmark outcome from the
        # farmer's perspective, but we keep the ABOVE label so the UI can colour it correctly
        return "ABOVE" if bench.higher_is == "worse" else "BELOW"
    return "REQUIRES_ATTENTION"


def _severity_for(bench: Benchmark, deviation_pct: float | None) -> Severity:
    if deviation_pct is None:
        return "moderate"
    for sev in ("critical", "high", "moderate", "low"):
        if sev in bench.escalate_at and deviation_pct >= bench.escalate_at[sev]:  # type: ignore[index]
            return sev  # type: ignore[return-value]
    return "informational"


def _severity_for_boolean(bench: Benchmark) -> Severity:
    return "high" if "high" in bench.escalate_at else "moderate"


# ── Human-readable reasons ────────────────────────────────────────────────────


def _meets_reason(b: Benchmark, v: float, r: tuple[float | None, float | None]) -> str:
    if b.op == "in_range":
        return f"Observed {v:g} {b.unit} is within the acceptable range {r[0]:g} to {r[1]:g}."
    if b.op == "at_least":
        return f"Observed {v:g} {b.unit} meets the minimum of {r[0]:g}."
    if b.op == "at_most":
        return f"Observed {v:g} {b.unit} stays within the maximum of {r[1]:g}."
    return "Observed value meets the benchmark."


def _outside_reason(b: Benchmark, v: float, r: tuple[float | None, float | None],
                    side: str, severity: Severity) -> str:
    bound = r[0] if side == "below" else r[1]
    dir_word = "below" if side == "below" else "above"
    bound_str = f"{bound:g}" if bound is not None else "the benchmark"
    return (f"Observed {v:g} {b.unit} is {dir_word} the acceptable {bound_str}; "
            f"classified {severity}.")


def _boolean_reason(b: Benchmark, meets: bool) -> str:
    if b.indicator_id == "irrigation_available":
        return "Irrigation source reported." if meets else (
            "No irrigation source reported; this parcel relies on rainfall only."
        )
    return "Boolean benchmark met." if meets else "Boolean benchmark not met."


# ── Findings (YES / NO / INSUFFICIENT) ────────────────────────────────────────


def _finding_from(row: dict[str, Any]) -> dict[str, Any]:
    if row["status"] == "INSUFFICIENT_DATA":
        finding: Finding = "INSUFFICIENT_EVIDENCE"
    elif row["status"] in ("MEETS", "ABOVE") and row["severity"] == "informational":
        finding = "YES"
    elif row["status"] == "MEETS":
        finding = "YES"
    else:
        finding = "NO"
    return {
        "indicator_id": row["indicator_id"],
        "label": row["label"],
        "finding": finding,
        "severity": row["severity"],
        "reason": row["reason"],
        "benchmark_source_id": row["source"]["id"],
        "is_illustrative_benchmark": row["source"]["is_illustrative"],
    }


# ── Evidence quality ──────────────────────────────────────────────────────────


def _evidence_quality(sections: dict[str, Any], rows: list[dict[str, Any]],
                      request_context: dict[str, Any]) -> dict[str, Any]:
    total = len(rows) or 1
    insufficient = sum(1 for r in rows if r["status"] == "INSUFFICIENT_DATA")
    coverage_ratio = (total - insufficient) / total

    # Each factor is a 0-1 score so the overall is their weighted average. Weights sum to 1.
    completeness = round(coverage_ratio, 3)
    source_verified = 0.0 if request_context.get("uses_synthetic_data") else 1.0
    uses_user_supplied = bool(request_context.get("uses_unverified_supplied_data"))
    source_verified = min(source_verified, 0.5 if uses_user_supplied else 1.0)

    recency = _recency_score(sections)
    coverage_sufficient = _coverage_score(sections)
    missing_imputed = _missing_imputed_score(sections)
    indicator_count = _indicator_count_score(sections)

    factors = {
        "data_completeness": completeness,
        "source_verification": round(source_verified, 2),
        "observation_recency": recency,
        "coverage_sufficient_share": coverage_sufficient,
        "missing_or_estimated_values": missing_imputed,
        "available_indicator_count": indicator_count,
    }
    weights = {
        "data_completeness": 0.25,
        "source_verification": 0.20,
        "observation_recency": 0.15,
        "coverage_sufficient_share": 0.15,
        "missing_or_estimated_values": 0.15,
        "available_indicator_count": 0.10,
    }
    score = round(sum(factors[k] * weights[k] for k in factors) * 100)
    classification = _evidence_class(score, insufficient)
    return {
        "score": score,
        "classification": classification,
        "factors": factors,
        "factor_weights": weights,
        "explanation": _explain_evidence(classification, factors, insufficient),
    }


def _recency_score(sections: dict[str, Any]) -> float:
    """1.0 if the engine reported recent observations, 0.5 if older, 0.0 if we can't tell."""
    seasons = _section(sections, "seasonal_ndvi").get("seasons") or []
    if not seasons:
        return 0.0
    recent_ids = [s.get("season_id", "") for s in seasons[-2:]]
    if any("2023" in s or "2024" in s or "2025" in s or "2026" in s for s in recent_ids):
        return 1.0
    return 0.5


def _coverage_score(sections: dict[str, Any]) -> float:
    oks = 0
    total = 0
    for name in ("seasonal_ndvi", "crop_vegetation_health", "irrigation", "rainfall_drought",
                 "temperature_heat_stress", "market_road_access"):
        sec = _section(sections, name)
        if not sec:
            continue
        total += 1
        if sec.get("status") == "ok":
            oks += 1
    if total == 0:
        return 0.0
    return round(oks / total, 3)


def _missing_imputed_score(sections: dict[str, Any]) -> float:
    """1.0 if no season flagged as imputed; drops with each imputed season."""
    seasons = _section(sections, "seasonal_ndvi").get("seasons") or []
    if not seasons:
        return 0.0
    imputed = sum(1 for s in seasons if s.get("imputed"))
    return round(max(0.0, 1.0 - imputed / max(len(seasons), 1)), 3)


def _indicator_count_score(sections: dict[str, Any]) -> float:
    present = sum(1 for k in ("seasonal_ndvi", "crop_vegetation_health", "irrigation", "rainfall_drought",
                              "temperature_heat_stress", "market_road_access") if _section(sections, k))
    return round(present / 6, 3)


def _evidence_class(score: int, insufficient: int) -> Literal["HIGH", "MODERATE", "LOW", "INSUFFICIENT"]:
    if insufficient > len(BASE_BENCHMARKS) * 0.6:
        return "INSUFFICIENT"
    if score >= 75:
        return "HIGH"
    if score >= 55:
        return "MODERATE"
    if score >= 35:
        return "LOW"
    return "INSUFFICIENT"


def _explain_evidence(cls: str, factors: dict[str, float], insufficient: int) -> str:
    parts: list[str] = [f"Overall evidence classification: {cls}."]
    if factors["source_verification"] < 1.0:
        parts.append("Some or all source data is synthetic or user-supplied, not independently verified.")
    if factors["data_completeness"] < 0.75:
        parts.append(f"{(1 - factors['data_completeness']) * 100:.0f}% of benchmarks have insufficient data.")
    if factors["observation_recency"] < 1.0:
        parts.append("Most recent observation windows are older than 2023.")
    if factors["missing_or_estimated_values"] < 1.0:
        parts.append("Some seasonal values were imputed by the engine rather than observed.")
    if insufficient >= 3:
        parts.append(f"{insufficient} benchmark comparisons produced insufficient-evidence findings.")
    if len(parts) == 1:
        parts.append("All reliability factors were satisfied.")
    return " ".join(parts)


# ── Red flags ─────────────────────────────────────────────────────────────────


_SEV_ORDER = {"critical": 5, "high": 4, "moderate": 3, "low": 2, "informational": 1}


def _red_flags(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Promote failing benchmark rows to red flags, kept in severity order."""
    flags = [_flag_from_row(r) for r in rows if _is_flag(r)]
    flags.sort(key=lambda f: (-_SEV_ORDER[f["severity"]], f["indicator_id"]))
    return flags


def _is_flag(r: dict[str, Any]) -> bool:
    if r["status"] == "INSUFFICIENT_DATA":
        return False  # evidence gaps are tracked in evidence_quality, not as a red flag
    return r["severity"] in ("moderate", "high", "critical")


def _flag_from_row(r: dict[str, Any]) -> dict[str, Any]:
    low, high = r["expected_range"]["low"], r["expected_range"]["high"]
    expected = (f"between {low:g} and {high:g}" if low is not None and high is not None
                else f"at least {low:g}" if low is not None
                else f"at most {high:g}" if high is not None
                else "as declared")
    return {
        "indicator_id": r["indicator_id"],
        "label": r["label"],
        "severity": r["severity"],
        "status": r["status"],
        "observed_value": r["observed_value"],
        "expected": expected,
        "deviation": r["deviation"],
        "deviation_pct": r["deviation_pct"],
        "reason": r["reason"],
        "source_id": r["source"]["id"],
        "is_illustrative_benchmark": r["source"]["is_illustrative"],
        "recommended_follow_up": _follow_up(r),
    }


_FOLLOW_UPS = {
    "ndvi_peak": "Verify crop type and growth-stage calendar with the applicant; consider a field inspection "
                 "during peak canopy.",
    "ndvi_mean": "Review per-season NDVI for a persistent downward trend; check cropping intensity.",
    "vigour_mean": "Compare the parcel's NDVI against the documented peak of the financed crop; investigate "
                   "input use.",
    "ndvi_stability": "Discuss rotation and fallow pattern; recurring swings may indicate recurring stress.",
    "rainfall_deviation": "Cross-check with local met records; consider a weather index insurance product.",
    "drought_index_mean": "Review irrigation availability and recent soil moisture conditions.",
    "drought_index_max": "Ask about the worst-affected season and the applicant's recovery strategy.",
    "severe_drought_seasons": "Look for mitigation measures (drip, mulching) and repayment behaviour in past "
                              "drought seasons.",
    "irrigation_available": "If the applicant claims irrigation, request documentary proof (bore-well, canal "
                            "allocation).",
    "irrigation_reliability": "Ask about power availability, groundwater depth or canal rotation issues.",
    "water_availability_index": "Review irrigation reliability and seasonal rainfall together.",
    "irrigated_area_fraction": "Confirm the irrigated share with the applicant; rain-fed portions carry higher "
                               "weather risk.",
    "market_access_index": "Consider logistics costs in the cash-flow projection.",
    "distance_to_market_km": "Ask about aggregator or FPO arrangements that may reduce the effective distance.",
    "heat_stress_days": "Check heat-sensitive crop stages and shade/mulching practices.",
}


def _follow_up(row: dict[str, Any]) -> str:
    return _FOLLOW_UPS.get(row["indicator_id"], "Review the underlying observation with the applicant.")


# ── Debug helpers (not exported) ──────────────────────────────────────────────


def _dump_registry() -> list[dict[str, Any]]:
    return [asdict(b) for b in BASE_BENCHMARKS]
