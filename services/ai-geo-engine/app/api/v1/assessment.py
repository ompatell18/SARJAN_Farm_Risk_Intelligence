"""Integrated farm risk assessment endpoints (Phase 5). Route code only translates HTTP <-> service."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Path, Request
from fastapi.responses import JSONResponse

from app.assessment.errors import FAILED_HTTP_STATUS
from app.assessment.service import FarmAssessmentService
from app.schemas.assessment import (
    AssessmentHealthResponse,
    FarmAssessmentBatchRequest,
    FarmAssessmentBatchResponse,
    FarmAssessmentRequest,
    FarmAssessmentResponse,
)

router = APIRouter(prefix="/assessment", tags=["Assessment"])


def _service(request: Request) -> FarmAssessmentService:
    service = getattr(request.app.state, "assessment_service", None)
    if service is None:
        raise HTTPException(status_code=503, detail="Assessment service is not configured")
    return service


@router.get("/health", response_model=AssessmentHealthResponse)
async def assessment_health(request: Request) -> AssessmentHealthResponse:
    return AssessmentHealthResponse(**_service(request).health())


@router.post("/farm", response_model=FarmAssessmentResponse,
             responses={404: {"model": FarmAssessmentResponse, "description": "Parcel not found (status failed)"},
                        422: {"description": "Invalid request, geometry or indicator input"},
                        503: {"model": FarmAssessmentResponse, "description": "Data provider unavailable"}})
def assess_farm(payload: FarmAssessmentRequest, request: Request) -> JSONResponse:
    """Parcel -> indicators -> model input checks -> prediction -> SHAP explanation, in one call.

    ``completed`` and ``partially_available`` return HTTP 200; ``failed`` returns 404/422/503/500 with the
    same body shape. Decision support only: this endpoint never approves or rejects a loan.
    """
    result = _service(request).assess(payload)
    body = FarmAssessmentResponse(**result)
    code = 200 if body.status != "failed" else FAILED_HTTP_STATUS.get(body.error.code, 500)
    return JSONResponse(status_code=code, content=body.model_dump(mode="json"))


@router.post("/farm/batch", response_model=FarmAssessmentBatchResponse)
def assess_farm_batch(payload: FarmAssessmentBatchRequest, request: Request) -> FarmAssessmentBatchResponse:
    """Assess several parcels; each item is validated and assessed independently (HTTP 200 overall)."""
    service = _service(request)
    if len(payload.items) > service.max_batch_size:
        raise HTTPException(status_code=422, detail=f"Batch of {len(payload.items)} items exceeds "
                                                    f"ASSESSMENT_MAX_BATCH_SIZE={service.max_batch_size}")
    return FarmAssessmentBatchResponse(**service.assess_batch(payload.items))


@router.get("/{assessment_id}", response_model=FarmAssessmentResponse)
async def get_assessment(request: Request,
                         assessment_id: str = Path(pattern=r"^[0-9a-f]{32}$")) -> FarmAssessmentResponse:
    """A stored assessment from the in-memory repository (lost on restart; not shared across workers)."""
    doc = _service(request).get(assessment_id)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Assessment {assessment_id} not found in the in-memory "
                                                    "repository (results do not survive restarts)")
    return FarmAssessmentResponse(**doc)
