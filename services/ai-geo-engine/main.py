import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import resolve_service_path, settings
from app.core.logging import setup_logging
from app.core.exceptions import register_exception_handlers
from app.api.v1.router import v1_router
from app.schemas.health import HealthResponse, RootResponse
from app.assessment.service import FarmAssessmentService
from app.indicators.engine import IndicatorEngine
from app.narrative import NarrativeService
from app.indicators.providers.raster import RasterNDVIProvider
from app.indicators.providers.synthetic import SyntheticPhase2Provider
from app.indicators.providers.vector import VectorAccessProvider
from app.indicators.store import IndicatorStore
from app.scoring.risk_bands import RiskBands
from app.scoring.service import RiskModelService
from app.storage.repository import InMemoryResultRepository, ResultRepository

setup_logging()
logger = logging.getLogger(__name__)


def build_risk_service() -> RiskModelService:
    """Risk model service configured from environment settings (artifacts are loaded at startup)."""
    return RiskModelService(
        artifact_dir=resolve_service_path(settings.model_artifacts_dir),
        version=settings.model_version or None,
        bands=RiskBands(settings.risk_band_medium_min, settings.risk_band_high_min),
        top_n=settings.explanation_top_n,
        min_abs_contribution=settings.explanation_min_abs_contribution,
    )


def build_indicator_engine() -> IndicatorEngine:
    """Indicator engine with providers configured from environment settings (loaded at startup)."""
    raster = (RasterNDVIProvider(resolve_service_path(settings.ndvi_raster_dir),
                                 min_pixel_coverage=settings.ndvi_min_pixel_coverage)
              if settings.ndvi_raster_dir else None)
    vector = (VectorAccessProvider(resolve_service_path(settings.markets_geojson) if settings.markets_geojson else None,
                                   resolve_service_path(settings.roads_geojson) if settings.roads_geojson else None)
              if settings.markets_geojson or settings.roads_geojson else None)
    return IndicatorEngine(
        synthetic=SyntheticPhase2Provider(resolve_service_path(settings.indicator_synthetic_dataset_dir)),
        raster=raster, vector=vector, store=IndicatorStore(settings.indicator_cache_size),
        min_area_ha=settings.parcel_min_area_ha, max_area_ha=settings.parcel_max_area_ha,
        min_valid_acquisitions=settings.ndvi_min_valid_acquisitions,
    )


def _load_indicator_providers(engine: IndicatorEngine) -> None:
    for provider in (engine.synthetic, engine.raster, engine.vector):
        if provider is not None and not getattr(provider, "available", False):
            provider.load()  # never raises; failures are reported by /api/v1/indicators/health


def build_assessment_repository() -> ResultRepository:
    """Assessment result repository. Only the in-memory backend exists (not durable, not shared)."""
    return InMemoryResultRepository(settings.assessment_cache_size, name="assessment_results")


def build_narrative_service() -> NarrativeService:
    """OpenAI-backed narrative service; stays disabled when the key or kill switch says so."""
    return NarrativeService(
        enabled=settings.narrative_enabled,
        api_key=settings.openai_api_key,
        model=settings.openai_model,
        temperature=settings.openai_temperature,
        max_tokens=settings.openai_max_tokens,
        request_timeout_s=settings.openai_request_timeout_s,
        cache_size=settings.narrative_cache_size,
    )


def create_app(risk_service: RiskModelService | None = None,
               indicator_engine: IndicatorEngine | None = None,
               assessment_repository: ResultRepository | None = None,
               narrative_service: NarrativeService | None = None) -> FastAPI:
    service = risk_service or build_risk_service()
    engine = indicator_engine or build_indicator_engine()
    # Reuses the startup-loaded model and indicator providers; nothing is loaded per request.
    assessment = FarmAssessmentService(engine, service, assessment_repository or build_assessment_repository(),
                                       max_batch_size=settings.assessment_max_batch_size)
    narrative = narrative_service or build_narrative_service()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Load the pre-trained model once at startup. Training never happens here; a missing or
        # incompatible artifact leaves the API running with risk endpoints returning 503.
        if not service.ready:
            service.load()
        _load_indicator_providers(engine)
        yield

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=settings.app_description,
        docs_url="/docs" if settings.api_docs_enabled else None,
        redoc_url="/redoc" if settings.api_docs_enabled else None,
        openapi_url="/openapi.json" if settings.api_docs_enabled else None,
        lifespan=lifespan,
    )
    app.state.risk_service = service
    app.state.indicator_engine = engine
    app.state.assessment_service = assessment
    app.state.narrative_service = narrative

    register_exception_handlers(app)
    app.include_router(v1_router, prefix="/api/v1")

    @app.get("/", response_model=RootResponse, tags=["Info"])
    async def root() -> RootResponse:
        return RootResponse(
            name=settings.app_name,
            version=settings.app_version,
            description=settings.app_description,
            environment=settings.environment,
        )

    @app.get("/health", response_model=HealthResponse, tags=["Health"])
    async def health() -> HealthResponse:
        return HealthResponse(
            status="healthy",
            service=settings.app_name,
            version=settings.app_version,
        )

    logger.info("Kshetrapal AI & Geospatial Engine initialised [env=%s]", settings.environment)
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
    )
