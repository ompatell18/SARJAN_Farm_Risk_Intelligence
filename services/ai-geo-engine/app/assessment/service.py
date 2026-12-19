"""Integrated farm risk assessment service (Phase 5).

Workflow for one parcel::

    request -> parcel lookup / boundary validation        (IndicatorEngine)
            -> agricultural indicators + model input      (IndicatorEngine.calculate, once)
            -> compatibility checks                       (compatibility.run_checks)
            -> prediction + SHAP explanation              (RiskModelService.predict, model loaded at startup)
            -> consistency checks, response, repository

No indicator, feature or prediction logic is re-implemented here. A prediction is returned only when
every blocking check passes and the explanation succeeds; otherwise the assessment is
``partially_available`` (indicators, no score) or ``failed``.
"""

from __future__ import annotations

import hashlib
import logging
import math
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError

from app.assessment.compatibility import Check, blocking_failures, run_checks
from app.assessment.errors import AssessmentStatus, ErrorCode
from app.benchmarks import BENCHMARK_REGISTRY_VERSION, build_benchmark_payload
from app.explainability.shap_explainer import ExplanationError
from app.indicators.engine import IndicatorEngine
from app.indicators.errors import GeometryValidationError, IndicatorInputError, ProviderError
from app.indicators.providers.base import LoanTerms
from app.indicators.requests import to_domain
from app.schemas.assessment import FarmAssessmentRequest
from app.schemas.indicators import IndicatorCalculateRequest
from app.scoring.risk_bands import risk_score
from app.scoring.service import DECISION_SUPPORT_NOTICE, ModelNotReadyError, RiskModelService
from app.storage.repository import ResultRepository

logger = logging.getLogger(__name__)

ASSESSMENT_VERSION = "5.0.0"
ADDITIVITY_TOLERANCE = 2e-3  # |sum(SHAP) + base - logit(p)|, allowing for 5-6 dp rounding

DISCLAIMERS = {
    "decision_support": DECISION_SUPPORT_NOTICE,
    "not_an_automated_lending_decision": (
        "This assessment does not approve, reject or price any loan and must not be used as the sole basis "
        "for a credit decision."),
    "synthetic_data": (
        "The risk model was trained on synthetic Phase 2 data with proxy outcome labels. Synthetic indicator "
        "values are simulated and are not verified real-world agricultural evidence (not satellite, weather, "
        "irrigation, market or road observations)."),
}

LIMITATIONS = [
    "No real Sentinel-2, weather-station, irrigation-registry, market or road-network data is integrated; "
    "indicators come from synthetic Phase 2 records, caller-supplied values or locally configured files.",
    "Straight-line market distances from local map layers are not accepted as the road-distance model feature.",
    "Assessment results are stored in process memory only: lost on restart and not shared between workers.",
    "Model performance is limited (district-held-out test ROC-AUC below the 0.75 target); see model info.",
]

# Assessment section -> (engine indicator group, value keys, season keys, imputed-item keyword)
SECTIONS: dict[str, tuple[str, tuple[str, ...], tuple[str, ...], str | None]] = {
    "crop_vegetation_health": (
        "vegetation",
        ("vigour_mean_5s", "vigour_min_5s", "vigour_std_5s", "vigour_trend_slope", "poor_vigour_seasons",
         "cropped_seasons", "fallow_seasons", "crop_diversity_count", "primary_crop"),
        ("season_id", "crop_type", "vigour_index"), "vigour"),
    "seasonal_ndvi": (
        "vegetation",
        ("ndvi_mean_5s", "ndvi_min_5s", "ndvi_max_5s", "ndvi_seasonal_std_5s", "ndvi_intra_season_std_mean",
         "ndvi_trend_slope"),
        ("season_id", "ndvi_mean", "ndvi_min", "ndvi_max", "ndvi_std", "valid_observations",
         "scheduled_observations", "status", "imputed", "reason"), "ndvi"),
    "irrigation": (
        "irrigation",
        ("irrigation_available", "irrigation_type", "irrigation_reliability", "irrigated_area_fraction",
         "water_availability_index"),
        ("season_id", "water_availability_index"), None),
    "rainfall_drought": (
        "weather_drought",
        ("rainfall_dev_mean_pct", "rainfall_dev_std_pct", "rainfall_dev_min_pct", "drought_index_mean",
         "drought_index_max", "drought_exposure_seasons", "severe_drought_seasons"),
        ("season_id", "season_type", "rainfall_mm", "rainfall_normal_mm", "rainfall_deviation_pct",
         "rainfall_imputed", "drought_index", "drought_severity_level", "drought_severity_class"), "rainfall"),
    "temperature_heat_stress": (
        "weather_drought",
        ("tmax_mean_c", "tmax_anomaly_std_c", "heat_stress_days_mean"),
        ("season_id", "season_type", "tmax_mean_c", "tmax_anomaly_c", "heat_stress_days"), "tmax"),
    "market_road_access": (
        "market_access",
        ("distance_to_market_km", "distance_to_paved_road_km", "road_type", "road_access_index",
         "market_access_index"),
        (), None),
}

SECTION_LIMITATIONS: dict[str, list[str]] = {
    "crop_vegetation_health": ["Crop reference peak NDVI values used for vigour are Phase 2 modelling assumptions"],
    "seasonal_ndvi": ["Zonal NDVI uses pixel centres; mixed edge pixels are not area-weighted"],
    "irrigation": ["Irrigation drought-erosion factors in the water availability index are Phase 2 assumptions"],
    "rainfall_drought": ["The drought index is a district-level (regional) indicator, identical for parcels "
                         "in the same district and season"],
    "temperature_heat_stress": ["Heat-stress thresholds are 35 C (Kharif) and 32 C (Rabi), as in Phase 2"],
    "market_road_access": ["The model was trained on road-network market distance"],
}
SYNTHETIC_SECTION_NOTE = {
    "crop_vegetation_health": "Synthetic crop history and vigour, not field or satellite observations",
    "seasonal_ndvi": "Synthetic NDVI proxy values, NOT Sentinel-2 or other satellite observations",
    "irrigation": "Synthetic irrigation record, NOT an irrigation survey or registry entry",
    "rainfall_drought": "Synthetic rainfall and drought values, NOT weather-station or gridded observations",
    "temperature_heat_stress": "Synthetic temperature values, NOT weather-station or gridded observations",
    "market_road_access": "Synthetic market and road values; no real market locations or road network were used",
}


@dataclass
class _Context:
    """State of one assessment between indicator calculation and prediction."""

    assessment_id: str
    started: float
    req: FarmAssessmentRequest
    result: dict[str, Any]
    checks: list[Check]
    issues: list[dict[str, Any]] = field(default_factory=list)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def parcel_ref(parcel_id: str | None) -> str:
    """Non-reversible short reference for logs (parcel ids are not logged in clear)."""
    return hashlib.sha256((parcel_id or "").encode()).hexdigest()[:12] if parcel_id else "-"


class FarmAssessmentService:
    def __init__(self, engine: IndicatorEngine, risk_service: RiskModelService, repository: ResultRepository,
                 *, max_batch_size: int = 50) -> None:
        self.engine = engine
        self.risk = risk_service
        self.repository = repository
        self.max_batch_size = max(1, int(max_batch_size))

    # ── public API ────────────────────────────────────────────────────────────

    def health(self) -> dict[str, Any]:
        model = self.risk.health()
        engine = self.engine.health()
        if model["model_loaded"] and engine["status"] == "ready":
            status = "ready"
        elif model["model_loaded"] or engine["geometry_processing"]:
            status = "degraded"
        else:
            status = "unavailable"
        return {"status": status, "assessment_version": ASSESSMENT_VERSION, "model": model,
                "indicator_engine": {k: engine[k] for k in ("status", "providers", "real_data_sources_available",
                                                            "synthetic_data_sources_available")},
                "storage": self.repository.describe(), "max_batch_size": self.max_batch_size}

    def assess(self, req: FarmAssessmentRequest) -> dict[str, Any]:
        ctx = self._prepare(req)
        if isinstance(ctx, dict):
            return ctx
        return self._finish_with_model(ctx)

    def assess_raw(self, payload: Any) -> dict[str, Any]:
        """Validate one raw request (batch item) and assess it; validation errors give a failed result."""
        try:
            req = FarmAssessmentRequest.model_validate(payload)
        except ValidationError as exc:
            errors = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]}
                      for e in exc.errors(include_url=False, include_input=False)]
            pid = payload.get("parcel_id") if isinstance(payload, dict) else None
            return self._failed(uuid.uuid4().hex, time.perf_counter(), pid if isinstance(pid, str) else None,
                                ErrorCode.INVALID_REQUEST, "Request failed validation", errors)
        return self.assess(req)

    def assess_batch(self, items: list[Any]) -> dict[str, Any]:
        if len(items) > self.max_batch_size:
            raise ValueError(f"Batch of {len(items)} items exceeds ASSESSMENT_MAX_BATCH_SIZE={self.max_batch_size}")
        batch_id = uuid.uuid4().hex
        results = []
        for i, item in enumerate(items):
            try:
                res = self.assess_raw(item)
            except Exception:  # defensive: one item must never break the batch
                logger.exception("assessment batch=%s index=%d unexpected failure", batch_id, i)
                res = self._failed(uuid.uuid4().hex, time.perf_counter(), None, ErrorCode.INTERNAL_ERROR,
                                   "Unexpected error while assessing this item")
            pid = res.get("parcel", {}) or {}
            results.append({"index": i, "parcel_id": pid.get("parcel_id") or res.get("_parcel_id"), **res})
        for r in results:
            r.pop("_parcel_id", None)
        summary = {"total": len(results)}
        for st in AssessmentStatus:
            summary[st.value] = sum(1 for r in results if r["status"] == st)
        if summary["completed"] == len(results):
            overall = "all_completed"
        elif summary["failed"] == len(results):
            overall = "all_failed"
        else:
            overall = "partial_success"
        logger.info("assessment_batch id=%s total=%d completed=%d partial=%d failed=%d", batch_id, len(results),
                    summary["completed"], summary["partially_available"], summary["failed"])
        return {"batch_id": batch_id, "overall_status": overall, "summary": summary, "results": results,
                "disclaimers": DISCLAIMERS}

    def get(self, assessment_id: str) -> dict[str, Any] | None:
        doc = self.repository.get(assessment_id)
        if doc is not None:
            doc["storage"] = {**self.repository.describe(), "retrieval": "stored_result"}
        return doc

    # ── stages ────────────────────────────────────────────────────────────────

    def _prepare(self, req: FarmAssessmentRequest) -> _Context | dict[str, Any]:
        aid, t0 = uuid.uuid4().hex, time.perf_counter()
        pid = req.parcel_id
        if req.data_mode == "synthetic_demonstration" and not self.engine.knows_parcel(pid):
            syn = self.engine.synthetic
            if syn is None or not getattr(syn, "available", False):
                return self._failed(aid, t0, pid, ErrorCode.PROVIDER_ERROR,
                                    "Synthetic parcel record provider is unavailable")
            return self._failed(aid, t0, pid, ErrorCode.PARCEL_NOT_FOUND,
                                f"Parcel {pid!r} is not in the synthetic demonstration dataset")
        if not req.boundary_wkt and (req.data_mode == "real_supplied" or not self.engine.knows_parcel(pid)):
            syn = self.engine.synthetic
            if req.data_mode != "real_supplied" and (syn is None or not getattr(syn, "available", False)):
                return self._failed(aid, t0, pid, ErrorCode.PROVIDER_ERROR,
                                    "Parcel record provider is unavailable and no boundary was supplied")
            return self._failed(aid, t0, pid, ErrorCode.PARCEL_NOT_FOUND,
                                f"Parcel {pid!r} is not held by any configured provider; supply boundary_wkt and "
                                "indicator data to assess it")
        ag = req.agricultural_indicators
        ndvi_seasons = req.ndvi_seasons or (ag.vegetation.ndvi_seasons if ag and ag.vegetation else None)
        crop_seasons = req.crop_seasons or (ag.vegetation.crop_seasons if ag and ag.vegetation else None)
        weather_seasons = req.weather_seasons or (ag.weather.weather_seasons if ag and ag.weather else None)
        irrigation = req.irrigation or (ag.irrigation if ag else None)
        if irrigation is not None and ag and ag.drought_water:
            updates = {}
            if irrigation.water_availability_index is None and ag.drought_water.water_availability_index is not None:
                updates["water_availability_index"] = ag.drought_water.water_availability_index
            if irrigation.seasonal_water_availability is None and ag.drought_water.seasonal_water_availability is not None:
                updates["seasonal_water_availability"] = ag.drought_water.seasonal_water_availability
            if irrigation.seasonal_water_stress is None and ag.drought_water.seasonal_water_stress is not None:
                updates["seasonal_water_stress"] = ag.drought_water.seasonal_water_stress
            if updates:
                irrigation = irrigation.model_copy(update=updates)
        market = req.market or (ag.market if ag else None)
        indicator_metadata = ag.model_dump(exclude_none=True, exclude={"vegetation", "weather", "drought_water", "irrigation", "market"}) if ag else {}
        try:
            ireq = to_domain(IndicatorCalculateRequest(
                parcel_id=pid, boundary_wkt=req.boundary_wkt, crs_epsg=req.crs_epsg,
                declared_area_ha=req.declared_area_ha, soil_type=req.soil_type,
                sources={**req.sources.model_dump(), "loan_terms": "supplied"},
                ndvi_seasons=ndvi_seasons, crop_seasons=crop_seasons, weather_seasons=weather_seasons,
                irrigation=irrigation, market=market, include_model_input=True),
                data_mode=req.data_mode, indicator_metadata=indicator_metadata)
            lt = req.loan_terms
            ireq.loan_terms = LoanTerms(loan_to_sof_ratio=lt.loan_to_sof_ratio, loan_amount_inr=lt.loan_amount_inr,
                                        scale_of_finance_inr_ha=lt.scale_of_finance_inr_ha,
                                        financed_crop=lt.financed_crop)
            result = self.engine.calculate(ireq, store=req.store_result)
        except GeometryValidationError as exc:
            return self._failed(aid, t0, pid, ErrorCode.INVALID_GEOMETRY, "Parcel geometry is invalid",
                                list(exc.messages))
        except IndicatorInputError as exc:
            return self._failed(aid, t0, pid, ErrorCode.INVALID_INDICATOR_INPUT, "Indicator input is invalid",
                                list(exc.messages))
        except ProviderError as exc:
            return self._failed(aid, t0, pid, ErrorCode.PROVIDER_ERROR, f"Data provider error: {exc}")
        except Exception:
            logger.exception("assessment id=%s parcel_ref=%s indicator stage failed", aid, parcel_ref(pid))
            return self._failed(aid, t0, pid, ErrorCode.INTERNAL_ERROR, "Unexpected error while calculating "
                                                                         "indicators")

        loaded = self.risk.loaded if self.risk.ready else None
        checks = run_checks(result, financed_season=req.loan_terms.financed_season,
                            model_feature_names=loaded.metadata.get("feature_names") if loaded else None,
                            training_reference=loaded.metadata.get("reason_reference") if loaded else None)
        ctx = _Context(aid, t0, req, result, checks)
        for c in checks:
            if not c.passed:
                ctx.issues.append({"code": c.error_code or "WARNING", "severity": "blocking" if c.blocking
                                   else "warning", "check": c.name, "message": c.detail})
        if blocking_failures(checks):
            return self._build(ctx, AssessmentStatus.PARTIALLY_AVAILABLE)
        return ctx

    def _finish_with_model(self, ctx: _Context) -> dict[str, Any]:
        if not self.risk.ready:
            return self._withheld(ctx, ErrorCode.MODEL_UNAVAILABLE,
                                  f"Risk model is not available: {self.risk.error}")
        features = ctx.result["model_input"]["features"]
        try:
            pred = self.risk.predict([{"parcel_id": ctx.req.parcel_id, **features}])[0]
        except ModelNotReadyError as exc:
            return self._withheld(ctx, ErrorCode.MODEL_UNAVAILABLE, f"Risk model is not available: {exc}")
        except ExplanationError as exc:
            return self._withheld(ctx, ErrorCode.EXPLANATION_FAILED,
                                  f"Explanation could not be generated, so no score is returned ({exc})")
        except Exception:
            logger.exception("assessment id=%s parcel_ref=%s prediction failed", ctx.assessment_id,
                             parcel_ref(ctx.req.parcel_id))
            return self._withheld(ctx, ErrorCode.PREDICTION_FAILED, "Unexpected error during prediction")

        consistency = self._consistency(pred)
        if not consistency["passed"]:
            return self._withheld(ctx, ErrorCode.EXPLANATION_FAILED,
                                  "Prediction and explanation are inconsistent; no score is returned",
                                  [consistency])
        return self._build(ctx, AssessmentStatus.COMPLETED, pred, consistency)

    # ── helpers ───────────────────────────────────────────────────────────────

    def _consistency(self, pred: dict[str, Any]) -> dict[str, Any]:
        p = pred["predicted_probability"]
        band_ok = pred["risk_band"] == self.risk.bands.band(p)
        score_ok = pred["risk_score"] == risk_score(p)
        pc = min(max(p, 1e-12), 1 - 1e-12)
        additivity = abs(sum(pred["feature_contributions"].values()) + pred["base_value_log_odds"]
                         - math.log(pc / (1 - pc)))
        add_ok = additivity <= ADDITIVITY_TOLERANCE
        return {"passed": band_ok and score_ok and add_ok, "risk_band_matches_probability": band_ok,
                "risk_score_matches_probability": score_ok, "shap_additivity_error_log_odds": round(additivity, 6),
                "shap_additivity_tolerance": ADDITIVITY_TOLERANCE, "shap_additive": add_ok}

    def _withheld(self, ctx: _Context, code: ErrorCode, message: str, details: list | None = None) -> dict:
        ctx.issues.append({"code": code, "severity": "blocking", "check": "prediction", "message": message,
                           **({"details": details} if details else {})})
        return self._build(ctx, AssessmentStatus.PARTIALLY_AVAILABLE)

    def _failed(self, aid: str, t0: float, pid: str | None, code: ErrorCode, message: str,
                details: list | None = None) -> dict[str, Any]:
        doc = {"assessment_id": aid, "status": AssessmentStatus.FAILED.value, "assessment_version": ASSESSMENT_VERSION,
               "assessed_at_utc": _now(), "data_mode": None, "data_completeness": None,
               "available_indicator_groups": [], "missing_indicator_groups": [], "prediction_available": False,
               "error": {"code": code.value, "message": message, "details": details or []},
               "issues": [{"code": code.value, "severity": "blocking", "check": "request", "message": message}],
               "parcel": None, "loan_terms": None, "agricultural_indicators": None, "model_input_validation": None,
               "risk_prediction": None, "explainability": None, "data_provenance": None,
               "disclaimers": DISCLAIMERS, "limitations": LIMITATIONS, "storage": None,
               "processing_ms": round((time.perf_counter() - t0) * 1000, 1), "_parcel_id": pid}
        logger.info("assessment id=%s parcel_ref=%s status=failed code=%s duration_ms=%.1f", aid, parcel_ref(pid),
                    code.value, doc["processing_ms"])
        return doc

    def _build(self, ctx: _Context, status: AssessmentStatus, pred: dict | None = None,
               consistency: dict | None = None) -> dict[str, Any]:
        r, req = ctx.result, ctx.req
        mi = r["model_input"] or {}
        dq = r.get("data_quality") or {}
        group_status = dq.get("group_status") or {}
        available_groups = [g for g, s in group_status.items() if s == "ok"]
        missing_groups = [g for g, s in group_status.items() if s != "ok"]
        total_groups = len(group_status)
        req_total = int(mi.get("required_input_fields") or 38)
        missing_feat_count = len(mi.get("missing_features") or [])
        req_present = max(0, req_total - missing_feat_count) if mi else 0
        ind_groups = (r.get("indicators") or {}).values()
        ind_syn = any((g.get("provenance") or {}).get("is_synthetic") is True for g in ind_groups)
        ind_sup = any((g.get("provenance") or {}).get("source_type") == "user_supplied" for g in ind_groups)
        if req.data_mode == "synthetic_demonstration" or (ind_syn and not ind_sup):
            resolved_mode = "synthetic_demonstration"
        elif ind_syn and ind_sup:
            resolved_mode = "mixed"
        else:
            resolved_mode = "real_supplied"
        completeness = {
            "available_groups": available_groups,
            "missing_groups": missing_groups,
            "available_count": len(available_groups),
            "total_groups": total_groups,
            "completeness_pct": round((len(available_groups) / total_groups) * 100, 1) if total_groups else 0.0,
            "required_features_present": req_present,
            "required_features_total": req_total,
            "encoded_features_total": int(mi.get("expected_feature_count") or 59),
            "requested_data_mode": req.data_mode,
        }
        blocking = [i for i in ctx.issues if i["severity"] == "blocking"]
        error = None
        if blocking:
            error = {"code": blocking[0]["code"], "message": blocking[0]["message"],
                     "details": [i["code"] for i in blocking]}
        doc = {
            "assessment_id": ctx.assessment_id,
            "status": status.value,
            "assessment_version": ASSESSMENT_VERSION,
            "assessed_at_utc": _now(),
            "data_mode": resolved_mode,
            "data_completeness": completeness,
            "available_indicator_groups": available_groups,
            "missing_indicator_groups": missing_groups,
            "prediction_available": status == AssessmentStatus.COMPLETED and pred is not None,
            "error": error,
            "issues": ctx.issues,
            "parcel": self._parcel_section(r),
            "loan_terms": self._loan_section(r, req),
            "agricultural_indicators": self._indicator_sections(r),
            "model_input_validation": {
                "status": "passed" if not [c for c in ctx.checks if c.blocking and not c.passed] else "failed",
                "model_input_status": mi.get("status"),
                "required_input_fields": mi.get("required_input_fields"),
                "expected_encoded_features": mi.get("expected_feature_count"),
                "checks": [c.to_dict() for c in ctx.checks],
                "missing_features": mi.get("missing_features", []),
                "features": mi.get("features"),
            },
            "risk_prediction": self._prediction_section(pred) if pred else None,
            "explainability": self._explanation_section(pred, consistency) if pred else None,
            "data_provenance": self._provenance_section(r, mi),
            # Agricultural-intelligence block: benchmarks + YES/NO findings + evidence quality + red flags.
            # Additive to the response; existing clients that ignore unknown keys are unaffected.
            "agricultural_intelligence": self._agricultural_intelligence_section(r, req, pred),
            "benchmark_registry_version": BENCHMARK_REGISTRY_VERSION,
            "disclaimers": self._disclaimers(r),
            "limitations": LIMITATIONS,
            "storage": None,
            "processing_ms": round((time.perf_counter() - ctx.started) * 1000, 1),
        }
        if req.store_result:
            self.repository.put(ctx.assessment_id, doc)
            doc["storage"] = {**self.repository.describe(), "stored": True, "retrieval": "calculated"}
        logger.info("assessment id=%s parcel_ref=%s status=%s codes=%s synthetic=%s duration_ms=%.1f",
                    ctx.assessment_id, parcel_ref(req.parcel_id), status.value,
                    ",".join(i["code"] for i in blocking) or "-", r["data_quality"]["uses_synthetic_data"],
                    doc["processing_ms"])
        return doc

    def _parcel_section(self, r: dict) -> dict:
        g, a = r["geometry"], r.get("parcel_area") or {}
        soil = (r["static_attributes"].get("soil_type") or {})
        return {"parcel_id": r["parcel_id"], "farm_area_ha": a.get("model_area_ha"),
                "farm_area_basis": a.get("model_area_basis"), "geodesic_area_ha": a.get("geodesic_area_ha"),
                "recorded_area_ha": a.get("recorded_area_ha"), "geodesic_vs_recorded_pct": a.get("geodesic_vs_recorded_pct"),
                "geometry_valid": g["valid"], "geometry_type": g["geometry_type"], "perimeter_m": g["perimeter_m"],
                "centroid": g["centroid"], "bounds_wgs84": g["bounds_wgs84"], "crs": g["crs"],
                "geometry_warnings": g["warnings"], "soil_type": soil.get("value"),
                "held_by_record_provider": self.engine.knows_parcel(r["parcel_id"]),
                "boundary_source": g["provenance"]["source_id"]}

    @staticmethod
    def _loan_section(r: dict, req: FarmAssessmentRequest) -> dict:
        mi = r["model_input"] or {}
        feats = mi.get("features") or {}
        lt = req.loan_terms
        return {"loan_amount_inr": lt.loan_amount_inr, "scale_of_finance_inr_ha": lt.scale_of_finance_inr_ha,
                "financed_crop": lt.financed_crop, "financed_season": lt.financed_season,
                "loan_to_sof_ratio": feats.get("loan_to_sof_ratio", lt.loan_to_sof_ratio),
                "loan_to_sof_ratio_basis": mi.get("loan_to_sof_ratio_basis"),
                "loan_amount_per_ha": feats.get("loan_amount_per_ha"),
                "loan_amount_per_ha_basis": mi.get("loan_amount_per_ha_basis"),
                "provenance": {"source_type": "user_supplied", "is_synthetic": None,
                               "method": "supplied", "note": "Proposed terms supplied by the caller at sanction"}}

    @staticmethod
    def _indicator_sections(r: dict) -> dict:
        out = {}
        for name, (group, keys, season_keys, _) in SECTIONS.items():
            g = r["indicators"][group]
            sec = {"status": g["status"], "indicator_group": group,
                   "values": {k: g["values"].get(k) for k in keys}, "messages": g["messages"]}
            if season_keys and g.get("seasons"):
                sec["seasons"] = [{k: s.get(k) for k in season_keys if k in s} for s in g["seasons"]]
            if name == "market_road_access":
                details = g.get("details") or {}
                sec["distance_to_market_method"] = details.get("distance_to_market_method")
                sec["distance_to_market_definition"] = details.get("distance_to_market_definition")
            out[name] = sec
        return out

    def _prediction_section(self, pred: dict) -> dict:
        m = self.risk.loaded.metadata
        return {"predicted_high_risk_probability": pred["predicted_probability"],
                "risk_score": pred["risk_score"], "risk_score_scale": "0-100 = predicted probability x 100",
                "risk_band": pred["risk_band"], "risk_band_thresholds": pred["risk_band_thresholds"],
                "model_name": m["model_name"], "model_version": pred["model_version"],
                "model_type": m["model_type"], "target_definition": m["target_definition"],
                "prediction_point": m["prediction_point"]}

    @staticmethod
    def _explanation_section(pred: dict, consistency: dict | None) -> dict:
        return {"top_risk_increasing_contributors": pred["top_risk_contributors"],
                "top_protective_contributors": pred["protective_contributors"],
                "reason_codes": pred["reason_codes"], "shap_values": pred["feature_contributions"],
                "base_value_log_odds": pred["base_value_log_odds"], "method": pred["explanation_method"],
                "note": pred["explanation_note"], "consistency": consistency}

    @staticmethod
    def _provenance_section(r: dict, mi: dict) -> dict:
        missing = set(mi.get("missing_features") or [])
        groups = {}
        for name, (group, keys, _, keyword) in SECTIONS.items():
            g = r["indicators"][group]
            p = g.get("provenance") or {}
            items = p.get("imputed_items", [])
            if keyword:
                items = [i for i in items if keyword in i.lower()]
            limitations = list(SECTION_LIMITATIONS[name])
            if not p:
                limitations.insert(0, "No data source was available for this indicator group")
            elif p.get("is_synthetic"):
                limitations.insert(0, SYNTHETIC_SECTION_NOTE[name])
            elif p.get("source_type") == "user_supplied":
                limitations.insert(0, "Supplied by the caller; origin not verified by Kshetrapal")
            elif p.get("source_type") == "real_declared":
                limitations.insert(0, "Declared real by its source metadata; origin not independently verified")
            if name == "market_road_access" and (g.get("details") or {}).get("distance_to_market_method") == "straight_line":
                limitations.append("Straight-line distance understates road travel distance")
            groups[name] = {
                "indicator_group": group, "status": g["status"], "source": p.get("source_id"),
                "source_type": p.get("source_type"), "is_synthetic": p.get("is_synthetic"),
                "method": p.get("method"), "observation_period": p.get("observation_period"),
                "coverage_sufficient": p.get("coverage_sufficient"), "coverage": p.get("coverage"),
                "missing_values": [k for k in keys if k in missing],
                "imputed": bool(items), "imputed_items": items, "imputation_method": p.get("imputation_method")
                if items else None,
                "warnings": list(g["messages"]), "notes": p.get("notes", []), "limitations": limitations}
        static = r["static_attributes"]
        return {"indicator_groups": groups,
                "parcel_geometry": r["geometry"]["provenance"],
                "soil_type": (static.get("soil_type") or {}).get("provenance"),
                "summary": r["data_quality"], "sources": r["sources"]}

    def _agricultural_intelligence_section(self, r: dict, req: FarmAssessmentRequest,
                                           pred: dict | None) -> dict:
        """Agricultural benchmarks, YES/NO findings, evidence quality and red flags.

        Pulls from the already-computed indicator sections and the request's declared crop. District-level
        context comes from the ParcelRecord when the record provider has one (synthetic Phase 2 provider sets
        it); otherwise the benchmark registry falls back to its crop-only defaults.
        """
        sections = self._indicator_sections(r)
        dq = r.get("data_quality") or {}
        pid = r.get("parcel_id")
        district_code: str | None = None
        try:
            rec = self.engine.parcel_record(pid) if pid and hasattr(self.engine, "parcel_record") else None
            if rec is not None:
                district_code = getattr(rec, "district_code", None)
        except Exception:  # pragma: no cover - defensive, never blocks the response
            district_code = None
        request_context = {
            "financed_crop": getattr(req.loan_terms, "financed_crop", None),
            "financed_season": getattr(req.loan_terms, "financed_season", None),
            "district_code": district_code,
            "uses_synthetic_data": bool(dq.get("uses_synthetic_data")),
            "uses_unverified_supplied_data": bool(dq.get("uses_unverified_supplied_data")),
            "uses_real_declared_data": bool(dq.get("uses_real_declared_data")),
        }
        parcel_section = self._parcel_section(r)
        parcel_section = {**parcel_section, "district_code": district_code}
        return build_benchmark_payload(sections, parcel_section, request_context, pred)

    def _disclaimers(self, r: dict) -> dict[str, str]:
        d = dict(DISCLAIMERS)
        if r["data_quality"]["uses_synthetic_data"]:
            d["this_assessment"] = ("This assessment uses SYNTHETIC indicator data. It is a demonstration of the "
                                    "workflow, not evidence about a real farm.")
        elif r["data_quality"]["uses_unverified_supplied_data"]:
            d["this_assessment"] = "This assessment uses caller-supplied data whose origin Kshetrapal has not verified."
        if self.risk.ready:
            test = self.risk.loaded.metadata["metrics"]["selected"]["test"]
            auc = float(test["roc_auc"])
            status = "target 0.75 met" if auc >= 0.75 else "target 0.75 not met"
            d["model_performance"] = (f"District-held-out test ROC-AUC {auc:.3f} ({status}); "
                                      "scores are indicative only.")
        return d
