import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Root of the ai-geo-engine service; relative paths in settings resolve against it, not the CWD.
SERVICE_ROOT = Path(__file__).resolve().parents[2]


def resolve_service_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else SERVICE_ROOT / path


class Settings:
    """
    Application settings loaded from environment variables.
    Defaults are safe for local development; override via .env or shell env.
    """

    def __init__(self) -> None:
        self.app_name: str = os.getenv("APP_NAME", "Kshetrapal AI & Geospatial Engine")
        self.app_version: str = os.getenv("APP_VERSION", "1.0.0")
        self.app_description: str = os.getenv(
            "APP_DESCRIPTION",
            "Explainable Farm Credit & Risk Intelligence - AI & Geospatial Engine",
        )
        self.environment: str = os.getenv("ENVIRONMENT", "development")
        self.log_level: str = os.getenv("LOG_LEVEL", "INFO")
        # The engine has no authentication of its own: it must be reachable only by the Core API, so it binds
        # to loopback by default. Use 0.0.0.0 only inside an isolated container network (Phase 9 hardening).
        self.host: str = os.getenv("HOST", "127.0.0.1")
        self.port: int = int(os.getenv("PORT", "8000"))
        self.debug: bool = os.getenv("DEBUG", "false").lower() == "true"
        # The engine sends no CORS headers on purpose, so a browser can never read its responses: the web app
        # talks only to the Java Core API. (The former ALLOWED_ORIGINS setting was never wired and is removed.)
        # Interactive API docs (/docs, /redoc, /openapi.json) are served only in development unless overridden.
        self.api_docs_enabled: bool = os.getenv(
            "API_DOCS_ENABLED", "true" if self.environment == "development" else "false"
        ).lower() == "true"
        # Phase 2: root folder for generated synthetic datasets (relative to the service root).
        self.synthetic_data_dir: str = os.getenv("SYNTHETIC_DATA_DIR", "data/synthetic")

        # Phase 3: model artifacts, risk bands and explanation settings.
        self.model_artifacts_dir: str = os.getenv("MODEL_ARTIFACTS_DIR", "models")
        # Empty -> use the version named in <MODEL_ARTIFACTS_DIR>/LATEST.
        self.model_version: str = os.getenv("MODEL_VERSION", "").strip()
        self.training_dataset_dir: str = os.getenv("TRAINING_DATASET_DIR", "data/synthetic/pilot")
        self.risk_band_medium_min: float = float(os.getenv("RISK_BAND_MEDIUM_MIN", "0.15"))
        self.risk_band_high_min: float = float(os.getenv("RISK_BAND_HIGH_MIN", "0.30"))
        self.max_batch_size: int = int(os.getenv("MAX_BATCH_SIZE", "500"))
        self.explanation_top_n: int = int(os.getenv("EXPLANATION_TOP_N", "5"))
        self.explanation_min_abs_contribution: float = float(
            os.getenv("EXPLANATION_MIN_ABS_CONTRIBUTION", "0.01")
        )

        # Phase 5: integrated farm risk assessment.
        self.assessment_max_batch_size: int = int(os.getenv("ASSESSMENT_MAX_BATCH_SIZE", "50"))
        # In-memory assessment result repository size (not durable; see app/storage).
        self.assessment_cache_size: int = int(os.getenv("ASSESSMENT_CACHE_SIZE", "1000"))

        # Phase 4: geospatial & agricultural indicator engine.
        # Synthetic Phase 2 records used as the (clearly labelled) fallback data provider.
        self.indicator_synthetic_dataset_dir: str = os.getenv(
            "INDICATOR_SYNTHETIC_DATASET_DIR", "data/synthetic/pilot"
        )
        # Optional local NDVI GeoTIFF folder containing catalog.json (empty = not configured).
        self.ndvi_raster_dir: str = os.getenv("NDVI_RASTER_DIR", "").strip()
        # Optional local GeoJSON layers for market points and road lines (empty = not configured).
        self.markets_geojson: str = os.getenv("MARKETS_GEOJSON", "").strip()
        self.roads_geojson: str = os.getenv("ROADS_GEOJSON", "").strip()
        self.parcel_min_area_ha: float = float(os.getenv("PARCEL_MIN_AREA_HA", "0.01"))
        self.parcel_max_area_ha: float = float(os.getenv("PARCEL_MAX_AREA_HA", "100"))
        # A raster acquisition is usable only if this share of parcel pixels is valid.
        self.ndvi_min_pixel_coverage: float = float(os.getenv("NDVI_MIN_PIXEL_COVERAGE", "0.6"))
        # Usable acquisitions needed per season (Phase 2 used 3 clear observations).
        self.ndvi_min_valid_acquisitions: int = int(os.getenv("NDVI_MIN_VALID_ACQUISITIONS", "3"))
        # In-memory store of calculated indicators (process-local, not persisted).
        self.indicator_cache_size: int = int(os.getenv("INDICATOR_CACHE_SIZE", "1000"))

        # Tier-1 narrative (OpenAI). NARRATIVE_ENABLED is the kill switch; the service also disables
        # itself when OPENAI_API_KEY is empty. Everything stays off by default so the engine runs
        # unchanged until the key is provisioned.
        self.narrative_enabled: bool = os.getenv("NARRATIVE_ENABLED", "false").lower() == "true"
        self.openai_api_key: str = os.getenv("OPENAI_API_KEY", "").strip()
        self.openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
        self.openai_temperature: float = float(os.getenv("OPENAI_TEMPERATURE", "0.3"))
        self.openai_max_tokens: int = int(os.getenv("OPENAI_MAX_TOKENS", "600"))
        self.openai_request_timeout_s: float = float(os.getenv("OPENAI_REQUEST_TIMEOUT_S", "30"))
        self.narrative_cache_size: int = int(os.getenv("NARRATIVE_CACHE_SIZE", "512"))


settings = Settings()
