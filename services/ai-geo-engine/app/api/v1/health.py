import logging

from fastapi import APIRouter

from app.core.config import settings
from app.schemas.health import HealthResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
async def versioned_health() -> HealthResponse:
    logger.debug("Versioned health check requested")
    return HealthResponse(
        status="healthy",
        service=settings.app_name,
        version=settings.app_version,
    )
