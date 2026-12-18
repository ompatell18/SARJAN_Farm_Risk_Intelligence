"""Risk model endpoints: model info, health, single and batch prediction."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.core.config import settings
from app.explainability.shap_explainer import ExplanationError
from app.schemas.risk import (
    BatchItemResult,
    BatchPredictionRequest,
    BatchPredictionResponse,
    ModelHealthResponse,
    ModelInfoResponse,
    ParcelFeatures,
    RiskPredictionResponse,
)
from app.scoring.service import DECISION_SUPPORT_NOTICE, SYNTHETIC_DISCLAIMER, ModelNotReadyError, RiskModelService

logger = logging.getLogger(__name__)

model_router = APIRouter(prefix="/model", tags=["Model"])
risk_router = APIRouter(prefix="/risk", tags=["Risk"])


def _service(request: Request) -> RiskModelService:
    service = getattr(request.app.state, "risk_service", None)
    if service is None:
        raise HTTPException(status_code=503, detail="Risk model service is not configured")
    return service


def _ready_service(request: Request) -> RiskModelService:
    service = _service(request)
    if not service.ready:
        raise HTTPException(status_code=503, detail=f"Risk model not available: {service.error}")
    return service


@model_router.get("/info", response_model=ModelInfoResponse)
async def model_info(request: Request) -> ModelInfoResponse:
    service = _ready_service(request)
    return ModelInfoResponse(**service.info())


@risk_router.get("/health", response_model=ModelHealthResponse,
                 responses={503: {"model": ModelHealthResponse, "description": "Model not loaded"}})
async def risk_health(request: Request) -> JSONResponse:
    body = ModelHealthResponse(**_service(request).health())
    return JSONResponse(status_code=200 if body.model_loaded else 503, content=body.model_dump())


@risk_router.post("/predict", response_model=RiskPredictionResponse)
async def predict(features: ParcelFeatures, request: Request) -> RiskPredictionResponse:
    service = _ready_service(request)
    try:
        result = service.predict([features.model_dump()])[0]
    except ModelNotReadyError as exc:
        raise HTTPException(status_code=503, detail=f"Risk model not available: {exc}") from exc
    except ExplanationError as exc:
        logger.error("Explanation failed for parcel %s: %s", features.parcel_id, exc)
        raise HTTPException(status_code=500,
                            detail=f"Explanation generation failed; no prediction returned ({exc})") from exc
    return RiskPredictionResponse(**result)


@risk_router.post("/predict/batch", response_model=BatchPredictionResponse)
async def predict_batch(payload: BatchPredictionRequest, request: Request) -> BatchPredictionResponse:
    service = _ready_service(request)
    if len(payload.records) > settings.max_batch_size:
        raise HTTPException(status_code=422, detail=f"Batch of {len(payload.records)} records exceeds "
                                                    f"MAX_BATCH_SIZE={settings.max_batch_size}")
    items: list[BatchItemResult | None] = [None] * len(payload.records)
    valid: list[tuple[int, dict]] = []
    for i, raw in enumerate(payload.records):
        try:
            valid.append((i, ParcelFeatures.model_validate(raw).model_dump()))
        except ValidationError as exc:
            pid = raw.get("parcel_id") if isinstance(raw.get("parcel_id"), str) else None
            items[i] = BatchItemResult(index=i, parcel_id=pid, status="error",
                                       errors=exc.errors(include_url=False, include_input=False))

    def score(chunk: list[tuple[int, dict]]) -> None:
        for (i, rec), res in zip(chunk, service.predict([r for _, r in chunk]), strict=True):
            items[i] = BatchItemResult(index=i, parcel_id=rec.get("parcel_id"), status="ok",
                                       result=RiskPredictionResponse(**res))

    if valid:
        try:
            score(valid)
        except ModelNotReadyError as exc:
            raise HTTPException(status_code=503, detail=f"Risk model not available: {exc}") from exc
        except ExplanationError:
            # Isolate the failing record(s); never return an unexplained prediction.
            for one in valid:
                try:
                    score([one])
                except ExplanationError as exc:
                    items[one[0]] = BatchItemResult(index=one[0], parcel_id=one[1].get("parcel_id"), status="error",
                                                    errors=[{"type": "explanation_failed", "msg": str(exc)}])

    results = [r for r in items if r is not None]
    ok = sum(r.status == "ok" for r in results)
    return BatchPredictionResponse(
        model_version=service.loaded.version if service.loaded else "unknown",
        total=len(results), succeeded=ok, failed=len(results) - ok, results=results,
        decision_support_notice=DECISION_SUPPORT_NOTICE, synthetic_data_disclaimer=SYNTHETIC_DISCLAIMER,
    )
