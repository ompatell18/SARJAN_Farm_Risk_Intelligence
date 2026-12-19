"""Narrative endpoints (Tier-1 OpenAI integration).

All endpoints return HTTP 503 when the service is disabled (missing API key or kill switch), 422 for
bad requests and 502 when the upstream provider fails. The engine itself has no authentication: the
Java core-api is the only legitimate caller, which enforces Keycloak + rate limits in front.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.narrative import NarrativeDisabledError, NarrativeService
from app.narrative.service import (
    NarrativeBadRequestError,
    NarrativeResult,
    NarrativeUpstreamError,
)
from app.schemas.narrative import (
    BriefRequest,
    DraftCommentRequest,
    FarmerLetterRequest,
    NarrativeHealthResponse,
    NarrativeMeta,
    NarrativeResponse,
    OverrideCoachRequest,
    ReportRequest,
)

router = APIRouter(prefix="/narrative", tags=["Narrative"])


def _service(request: Request) -> NarrativeService:
    svc = getattr(request.app.state, "narrative_service", None)
    if svc is None:
        raise HTTPException(status_code=503, detail="Narrative service is not configured")
    return svc


def _to_response(result: NarrativeResult) -> NarrativeResponse:
    return NarrativeResponse(
        text=result.text,
        meta=NarrativeMeta(
            kind=result.kind,
            model=result.model,
            cached=result.cached,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            duration_ms=result.duration_ms,
            generated_at=result.generated_at,
        ),
    )


def _handle(call):
    try:
        return _to_response(call())
    except NarrativeDisabledError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except NarrativeBadRequestError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except NarrativeUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/health", response_model=NarrativeHealthResponse)
def narrative_health(request: Request) -> NarrativeHealthResponse:
    return NarrativeHealthResponse(**_service(request).health())


@router.post("/brief", response_model=NarrativeResponse)
def brief(payload: BriefRequest, request: Request) -> NarrativeResponse:
    svc = _service(request)
    return _handle(lambda: svc.brief(payload.assessment))


@router.post("/draft-comment", response_model=NarrativeResponse)
def draft_comment(payload: DraftCommentRequest, request: Request) -> NarrativeResponse:
    svc = _service(request)
    return _handle(lambda: svc.draft_comment(payload.assessment, payload.decision, payload.officer_note))


@router.post("/override-coach", response_model=NarrativeResponse)
def override_coach(payload: OverrideCoachRequest, request: Request) -> NarrativeResponse:
    svc = _service(request)
    return _handle(
        lambda: svc.override_coach(payload.assessment, payload.decision, payload.officer_reason)
    )


@router.post("/farmer-letter", response_model=NarrativeResponse)
def farmer_letter(payload: FarmerLetterRequest, request: Request) -> NarrativeResponse:
    svc = _service(request)
    return _handle(lambda: svc.farmer_letter(payload.assessment, payload.language))


@router.post("/report", response_model=NarrativeResponse)
def report(payload: ReportRequest, request: Request) -> NarrativeResponse:
    """Printable decision report body for one of three audiences (officer / farmer / bank).

    Emitted only after a decision is recorded: the caller must pass the officer decision as well as
    the assessment. The response is prose with explicit section tags the frontend styles into a
    print-ready page; the LLM never produces the header, officer identity, stamp or footer.
    """
    svc = _service(request)
    return _handle(lambda: svc.report(payload.assessment, payload.decision, payload.audience, payload.language))
