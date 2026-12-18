"""Indicator engine endpoints (Phase 4). Calculations live in ``app.indicators``; routes only translate."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Path, Request

from app.indicators.engine import IndicatorEngine, IndicatorRequest
from app.indicators.errors import GeometryValidationError, IndicatorInputError, ParcelNotFoundError, ProviderError
from app.indicators.requests import to_domain  # noqa: F401  (re-exported for backwards compatibility)
from app.schemas.indicators import (
    GeometryValidateRequest,
    GeometryValidateResponse,
    IndicatorCalculateRequest,
    IndicatorHealthResponse,
    IndicatorResponse,
)
from app.scoring.feature_contract import MODEL_FEATURES

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/indicators", tags=["Indicators"])


def _engine(request: Request) -> IndicatorEngine:
    engine = getattr(request.app.state, "indicator_engine", None)
    if engine is None:
        raise HTTPException(status_code=503, detail="Indicator engine is not configured")
    return engine


def _compatibility(request: Request, result: dict[str, Any]) -> dict[str, Any]:
    """Check the produced model input against the loaded Phase 3 model's feature schema (read-only)."""
    service = getattr(request.app.state, "risk_service", None)
    loaded = getattr(service, "loaded", None) if service is not None else None
    mi = result.get("model_input") or {}
    out: dict[str, Any] = {"model_input_status": mi.get("status"), "contract_feature_count": len(MODEL_FEATURES)}
    if loaded is None:
        out.update(model_loaded=False, compatible_with_loaded_model=None,
                   detail="No Phase 3 model loaded; compatibility checked against the feature contract only")
    else:
        names = loaded.metadata.get("feature_names", [])
        out.update(model_loaded=True, model_version=loaded.version, model_feature_count=len(names),
                   compatible_with_loaded_model=names == MODEL_FEATURES)
    if mi.get("status") == "ready":
        out["usage"] = "POST model_input.features to /api/v1/risk/predict (add parcel_id to echo it)"
    return out


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, GeometryValidationError):
        return HTTPException(status_code=422, detail=f"Invalid parcel geometry: {exc}")
    if isinstance(exc, IndicatorInputError):
        return HTTPException(status_code=422, detail=f"Invalid indicator input: {exc}")
    if isinstance(exc, ParcelNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, ProviderError):
        return HTTPException(status_code=503, detail=f"Data provider error: {exc}")
    raise exc


@router.get("/health", response_model=IndicatorHealthResponse)
async def indicators_health(request: Request) -> IndicatorHealthResponse:
    return IndicatorHealthResponse(**_engine(request).health())


@router.post("/geometry/validate", response_model=GeometryValidateResponse)
async def validate_geometry(body: GeometryValidateRequest, request: Request) -> GeometryValidateResponse:
    rep = _engine(request).validate_geometry(body.boundary_wkt, body.crs_epsg, body.declared_area_ha)
    return GeometryValidateResponse(parcel_id=body.parcel_id, **rep.to_dict())


@router.post("/calculate", response_model=IndicatorResponse)
async def calculate(body: IndicatorCalculateRequest, request: Request) -> IndicatorResponse:
    engine = _engine(request)
    try:
        result = engine.calculate(to_domain(body))
    except (GeometryValidationError, IndicatorInputError, ProviderError) as exc:
        raise _http_error(exc) from exc
    return IndicatorResponse(**result, retrieval="calculated", model_compatibility=_compatibility(request, result))


@router.get("/{parcel_id}", response_model=IndicatorResponse)
async def get_indicators(request: Request,
                         parcel_id: str = Path(max_length=64, pattern=r"^[A-Za-z0-9._:\-]+$")) -> IndicatorResponse:
    engine = _engine(request)
    try:
        result, how = engine.get(parcel_id)
    except (ParcelNotFoundError, GeometryValidationError, IndicatorInputError, ProviderError) as exc:
        raise _http_error(exc) from exc
    return IndicatorResponse(**result, retrieval=how, model_compatibility=_compatibility(request, result))
