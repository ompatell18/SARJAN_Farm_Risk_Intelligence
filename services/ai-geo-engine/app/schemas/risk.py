"""Request / response schemas for the risk model API (Phase 3)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError

SoilType = Literal["ALLUVIAL", "BLACK_COTTON", "RED_LATERITE", "ARID_SANDY"]
IrrigationType = Literal["CANAL", "TUBEWELL", "OPEN_WELL", "DRIP_SPRINKLER", "TANK", "NONE"]
RoadType = Literal["PAVED_ALL_WEATHER", "GRAVEL", "KUCHCHA"]
CropType = Literal["RICE", "WHEAT", "COTTON", "SOYBEAN", "MAIZE", "GROUNDNUT", "PIGEON_PEA", "PEARL_MILLET",
                   "SORGHUM", "MUSTARD", "CHICKPEA", "FALLOW"]
Seasons = Field(ge=0, le=5)
EPS = 1e-6


class ParcelFeatures(BaseModel):
    """Parcel-level features available at loan sanction review (five history seasons + proposed terms).

    Location identifiers, landholding size and any outcome information are intentionally not accepted.
    """

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, json_schema_extra={"examples": [{
        "parcel_id": "SYN-MH-YTL-000042", "irrigation_available": False, "irrigation_reliability": 0.0,
        "irrigated_area_fraction": 0.0, "water_availability_index": 0.48, "distance_to_market_km": 22.5,
        "distance_to_paved_road_km": 3.1, "road_access_index": 0.24, "market_access_index": 0.35,
        "ndvi_mean_5s": 0.38, "ndvi_min_5s": 0.12, "ndvi_max_5s": 0.68, "ndvi_seasonal_std_5s": 0.07,
        "ndvi_intra_season_std_mean": 0.15, "ndvi_trend_slope": -0.02, "vigour_mean_5s": 0.86,
        "vigour_min_5s": 0.71, "vigour_std_5s": 0.09, "vigour_trend_slope": -0.03, "poor_vigour_seasons": 0,
        "cropped_seasons": 4, "fallow_seasons": 1, "crop_diversity_count": 3, "rainfall_dev_mean_pct": -12.0,
        "rainfall_dev_std_pct": 38.0, "rainfall_dev_min_pct": -55.0, "tmax_mean_c": 32.1,
        "tmax_anomaly_std_c": 0.9, "heat_stress_days_mean": 21.0, "drought_index_mean": 0.8,
        "drought_index_max": 1.7, "drought_exposure_seasons": 2, "severe_drought_seasons": 1,
        "loan_to_sof_ratio": 1.1, "loan_amount_per_ha": 61000.0, "soil_type": "BLACK_COTTON",
        "irrigation_type": "NONE", "road_type": "GRAVEL", "primary_crop": "COTTON"}]})

    parcel_id: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9._:\-]+$",
                                  description="Caller's parcel reference (echoed back; not used by the model)")
    # Irrigation & water
    irrigation_available: bool
    irrigation_reliability: float = Field(ge=0, le=1)
    irrigated_area_fraction: float = Field(ge=0, le=1)
    water_availability_index: float = Field(ge=0, le=1)
    # Market access
    distance_to_market_km: float = Field(ge=0, le=200)
    distance_to_paved_road_km: float = Field(ge=0, le=100)
    road_access_index: float = Field(ge=0, le=1)
    market_access_index: float = Field(ge=0, le=1)
    # Synthetic NDVI proxies & crop vigour (five history seasons)
    ndvi_mean_5s: float = Field(ge=-1, le=1)
    ndvi_min_5s: float = Field(ge=-1, le=1)
    ndvi_max_5s: float = Field(ge=-1, le=1)
    ndvi_seasonal_std_5s: float = Field(ge=0, le=1)
    ndvi_intra_season_std_mean: float = Field(ge=0, le=1)
    ndvi_trend_slope: float = Field(ge=-1, le=1)
    vigour_mean_5s: float = Field(ge=0, le=2)
    vigour_min_5s: float = Field(ge=0, le=2)
    vigour_std_5s: float = Field(ge=0, le=2)
    vigour_trend_slope: float = Field(ge=-1, le=1)
    poor_vigour_seasons: int = Seasons
    cropped_seasons: int = Seasons
    fallow_seasons: int = Seasons
    crop_diversity_count: int = Seasons
    # Weather & drought (five history seasons)
    rainfall_dev_mean_pct: float = Field(ge=-100, le=500)
    rainfall_dev_std_pct: float = Field(ge=0, le=500)
    rainfall_dev_min_pct: float = Field(ge=-100, le=500)
    tmax_mean_c: float = Field(ge=10, le=50)
    tmax_anomaly_std_c: float = Field(ge=0, le=10)
    heat_stress_days_mean: float = Field(ge=0, le=183)
    drought_index_mean: float = Field(ge=0, le=10)
    drought_index_max: float = Field(ge=0, le=10)
    drought_exposure_seasons: int = Seasons
    severe_drought_seasons: int = Seasons
    # Proposed loan terms (known at sanction review)
    loan_to_sof_ratio: float = Field(gt=0, le=5)
    loan_amount_per_ha: float = Field(gt=0, le=1_000_000)
    # Categorical attributes
    soil_type: SoilType
    irrigation_type: IrrigationType
    road_type: RoadType
    primary_crop: CropType

    @model_validator(mode="after")
    def _consistency(self) -> "ParcelFeatures":
        problems = []
        if not (self.ndvi_min_5s - EPS <= self.ndvi_mean_5s <= self.ndvi_max_5s + EPS):
            problems.append("ndvi_min_5s <= ndvi_mean_5s <= ndvi_max_5s must hold")
        if self.vigour_min_5s > self.vigour_mean_5s + EPS:
            problems.append("vigour_min_5s must not exceed vigour_mean_5s")
        if self.cropped_seasons + self.fallow_seasons != 5:
            problems.append("cropped_seasons + fallow_seasons must equal 5")
        if self.severe_drought_seasons > self.drought_exposure_seasons:
            problems.append("severe_drought_seasons must not exceed drought_exposure_seasons")
        if self.drought_index_max + EPS < self.drought_index_mean:
            problems.append("drought_index_max must be >= drought_index_mean")
        if self.rainfall_dev_min_pct > self.rainfall_dev_mean_pct + EPS:
            problems.append("rainfall_dev_min_pct must be <= rainfall_dev_mean_pct")
        if self.irrigation_available != (self.irrigation_type != "NONE"):
            problems.append("irrigation_available must be false exactly when irrigation_type is NONE")
        if not self.irrigation_available and (self.irrigation_reliability > 0 or self.irrigated_area_fraction > 0):
            problems.append("irrigation_reliability and irrigated_area_fraction must be 0 without irrigation")
        if self.crop_diversity_count > self.cropped_seasons or self.poor_vigour_seasons > self.cropped_seasons:
            problems.append("crop_diversity_count and poor_vigour_seasons cannot exceed cropped_seasons")
        if (self.primary_crop == "FALLOW") != (self.cropped_seasons == 0):
            problems.append("primary_crop must be FALLOW exactly when cropped_seasons is 0")
        if problems:
            raise PydanticCustomError("inconsistent_features", "Inconsistent parcel features: {problems}",
                                      {"problems": "; ".join(problems)})
        return self


class Contributor(BaseModel):
    feature: str
    display_name: str
    value: float | str | bool
    contribution: float = Field(description="SHAP contribution in log-odds (positive increases estimated risk)")
    direction: Literal["increases_risk", "reduces_risk"]


class ReasonCode(BaseModel):
    code: str
    feature: str
    direction: Literal["increases_risk", "reduces_risk"]
    text: str
    value: float | str
    training_median: float | None
    contribution: float


class RiskPredictionResponse(BaseModel):
    parcel_id: str | None
    model_version: str
    predicted_probability: float = Field(ge=0, le=1)
    risk_score: int = Field(ge=0, le=100)
    risk_band: Literal["Low", "Medium", "High"]
    risk_band_thresholds: dict[str, float]
    top_risk_contributors: list[Contributor]
    protective_contributors: list[Contributor]
    reason_codes: list[ReasonCode] = Field(min_length=1)
    feature_contributions: dict[str, float]
    base_value_log_odds: float
    explanation_method: str
    explanation_note: str
    decision_support_notice: str
    synthetic_data_disclaimer: str


class BatchPredictionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Hard upper bound protects memory; the configurable MAX_BATCH_SIZE is enforced in the endpoint.
    records: list[dict[str, Any]] = Field(min_length=1, max_length=10_000)


class BatchItemResult(BaseModel):
    index: int
    parcel_id: str | None = None
    status: Literal["ok", "error"]
    result: RiskPredictionResponse | None = None
    errors: list[dict[str, Any]] | None = None


class BatchPredictionResponse(BaseModel):
    model_version: str
    total: int
    succeeded: int
    failed: int
    results: list[BatchItemResult]
    decision_support_notice: str
    synthetic_data_disclaimer: str


class ModelHealthResponse(BaseModel):
    status: Literal["ready", "unavailable"]
    model_loaded: bool
    model_version: str | None
    artifact_dir: str
    detail: str | None


class ModelInfoResponse(BaseModel):
    model_name: str
    model_version: str
    model_type: str
    algorithm: str
    trained_at_utc: str
    training_dataset: dict[str, Any]
    feature_count: int
    feature_names: list[str]
    prediction_point: str
    target_definition: str
    classification_threshold: float
    risk_bands: dict[str, str]
    split: dict[str, Any]
    evaluation_metrics: dict[str, Any]
    model_selection: dict[str, Any]
    synthetic_data_warning: str
    decision_support_notice: str
