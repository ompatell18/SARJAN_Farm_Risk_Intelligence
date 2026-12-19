"""Request / response schemas for the integrated farm risk assessment API (Phase 5).

Indicator inputs reuse the Phase 4 schemas; loan terms are specific to the assessment because the
caller (not a data provider) must supply the proposed terms.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.indicators.seasons import OUTCOME_SEASON
from app.schemas.indicators import (
    AgriculturalIndicatorsIn,
    CropSeasonIn,
    DataMode,
    IrrigationIn,
    MarketIn,
    NdviSeasonIn,
    ParcelId,
    SourceChoice,
    WeatherSeasonIn,
)
from app.schemas.risk import CropType, SoilType


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class AssessmentLoanTerms(_Strict):
    """Proposed loan terms at sanction (Phase 3 prediction point)."""

    loan_amount_inr: float = Field(gt=0, le=1e9, description="Proposed loan amount in INR")
    loan_to_sof_ratio: float | None = Field(
        default=None, gt=0, le=5,
        description="Proposed amount / (scale of finance x area). Give this or scale_of_finance_inr_ha.")
    scale_of_finance_inr_ha: float | None = Field(
        default=None, gt=0, le=1_000_000,
        description="Scale of finance of the financed crop (INR/ha); used to derive loan_to_sof_ratio")
    financed_crop: CropType | None = Field(default=None, description="Informational; not a model input")
    financed_season: str = Field(default=OUTCOME_SEASON,
                                 description=f"Season being financed. The model supports only {OUTCOME_SEASON}.")

    @field_validator("financed_crop")
    @classmethod
    def _not_fallow(cls, v: str | None) -> str | None:
        if v == "FALLOW":
            raise ValueError("financed_crop cannot be FALLOW")
        return v

    @field_validator("financed_season")
    @classmethod
    def _prediction_point(cls, v: str) -> str:
        if v != OUTCOME_SEASON:
            raise ValueError(f"The Phase 3 model was trained to assess loans financing {OUTCOME_SEASON} after "
                             f"five observed history seasons; financed_season {v!r} is not supported")
        return v

    @model_validator(mode="after")
    def _ratio_or_sof(self) -> AssessmentLoanTerms:
        if self.loan_to_sof_ratio is None and self.scale_of_finance_inr_ha is None:
            raise ValueError("Provide loan_to_sof_ratio or scale_of_finance_inr_ha with loan_amount_inr")
        return self


class AssessmentSources(_Strict):
    ndvi: Literal["auto", "supplied", "synthetic", "raster"] = "auto"
    crop_history: SourceChoice = "auto"
    weather: SourceChoice = "auto"
    irrigation: SourceChoice = "auto"
    market: Literal["auto", "supplied", "synthetic", "vector"] = "auto"


class FarmAssessmentRequest(_Strict):
    parcel_id: str = ParcelId
    loan_terms: AssessmentLoanTerms
    data_mode: DataMode = "auto"
    boundary_wkt: str | None = Field(default=None, min_length=1, max_length=200_000,
                                     description="Optional parcel boundary WKT (lon lat). Required for parcels "
                                                 "not held by a configured provider.")
    crs_epsg: int = Field(default=4326, ge=1024, le=999_999)
    declared_area_ha: float | None = Field(default=None, gt=0, le=10_000)
    soil_type: SoilType | None = None
    sources: AssessmentSources = Field(default_factory=AssessmentSources)
    agricultural_indicators: AgriculturalIndicatorsIn | None = None
    ndvi_seasons: list[NdviSeasonIn] | None = Field(default=None, min_length=1, max_length=10)
    crop_seasons: list[CropSeasonIn] | None = Field(default=None, min_length=1, max_length=10)
    weather_seasons: list[WeatherSeasonIn] | None = Field(default=None, min_length=1, max_length=10)
    irrigation: IrrigationIn | None = None
    market: MarketIn | None = None
    store_result: bool = Field(default=True, description="Keep the result in the (in-memory) repository")

    @model_validator(mode="after")
    def _no_conflicting_indicator_inputs(self) -> "FarmAssessmentRequest":
        ag = self.agricultural_indicators
        if ag is not None:
            if ag.vegetation is not None:
                if ag.vegetation.ndvi_seasons is not None and self.ndvi_seasons is not None:
                    raise ValueError("Provide ndvi_seasons either at top-level or inside agricultural_indicators.vegetation, not both")
                if ag.vegetation.crop_seasons is not None and self.crop_seasons is not None:
                    raise ValueError("Provide crop_seasons either at top-level or inside agricultural_indicators.vegetation, not both")
            if ag.weather is not None and ag.weather.weather_seasons is not None and self.weather_seasons is not None:
                raise ValueError("Provide weather_seasons either at top-level or inside agricultural_indicators.weather, not both")
            if ag.irrigation is not None and self.irrigation is not None:
                raise ValueError("Provide irrigation either at top-level or inside agricultural_indicators.irrigation, not both")
            if ag.market is not None and self.market is not None:
                raise ValueError("Provide market either at top-level or inside agricultural_indicators.market, not both")
        return self


class FarmAssessmentBatchRequest(_Strict):
    items: list[Any] = Field(min_length=1, description="Assessment requests (FarmAssessmentRequest objects); each "
                                                       "is validated independently, so one bad item fails alone")


class AssessmentError(BaseModel):
    code: str
    message: str
    details: list[Any] = Field(default_factory=list)


class FarmAssessmentResponse(BaseModel):
    assessment_id: str
    status: Literal["completed", "partially_available", "failed"]
    assessment_version: str
    assessed_at_utc: str
    data_mode: Literal["synthetic_demonstration", "real_supplied", "mixed"] | None = None
    data_completeness: dict[str, Any] | None = None
    available_indicator_groups: list[str] = Field(default_factory=list)
    missing_indicator_groups: list[str] = Field(default_factory=list)
    prediction_available: bool = False
    error: AssessmentError | None = None
    issues: list[dict[str, Any]] = Field(default_factory=list)
    parcel: dict[str, Any] | None = None
    loan_terms: dict[str, Any] | None = None
    agricultural_indicators: dict[str, Any] | None = None
    model_input_validation: dict[str, Any] | None = None
    risk_prediction: dict[str, Any] | None = None
    explainability: dict[str, Any] | None = None
    data_provenance: dict[str, Any] | None = None
    agricultural_intelligence: dict[str, Any] | None = None
    benchmark_registry_version: str | None = None
    disclaimers: dict[str, str]
    limitations: list[str] = Field(default_factory=list)
    storage: dict[str, Any] | None = None
    processing_ms: float | None = None


class BatchItem(FarmAssessmentResponse):
    index: int
    parcel_id: str | None = None


class FarmAssessmentBatchResponse(BaseModel):
    batch_id: str
    overall_status: Literal["all_completed", "partial_success", "all_failed"]
    summary: dict[str, int]
    results: list[BatchItem]
    disclaimers: dict[str, str]


class AssessmentHealthResponse(BaseModel):
    status: Literal["ready", "degraded", "unavailable"]
    assessment_version: str
    model: dict[str, Any]
    indicator_engine: dict[str, Any]
    storage: dict[str, Any]
    max_batch_size: int
