"""Request / response schemas for the indicator engine API (Phase 4)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.risk import CropType, IrrigationType, RoadType, SoilType

ParcelId = Field(max_length=64, pattern=r"^[A-Za-z0-9._:\-]+$")
SeasonId = Field(pattern=r"^(KHARIF_\d{4}|RABI_\d{4}_\d{2})$")
NdviValue = Field(ge=-1, le=1)
SourceChoice = Literal["auto", "supplied", "synthetic"]
DataMode = Literal["auto", "synthetic_demonstration", "real_supplied"]


def _validate_iso_timestamp(v: str | None) -> str | None:
    if v is None:
        return None
    text = v.strip()
    if not text:
        raise ValueError("observation timestamp/date cannot be blank")
    try:
        if len(text) == 10:
            date.fromisoformat(text)
        else:
            datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"invalid ISO-8601 date or timestamp {v!r}") from exc
    return text


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class GeometryValidateRequest(_Strict):
    boundary_wkt: str = Field(min_length=1, max_length=200_000, description="Parcel boundary as WKT POLYGON / "
                                                                             "MULTIPOLYGON (lon lat order)")
    crs_epsg: int = Field(default=4326, ge=1024, le=999_999, description="EPSG code of the WKT coordinates")
    parcel_id: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9._:\-]+$")
    declared_area_ha: float | None = Field(default=None, gt=0, le=10_000)

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{
        "parcel_id": "DEMO-001", "crs_epsg": 4326,
        "boundary_wkt": "POLYGON((75.7014226 30.9532842, 75.7030322 30.9544502, 75.7023174 30.9551758, "
                        "75.7007078 30.9540098, 75.7014226 30.9532842))"}]})


class GeometryValidateResponse(BaseModel):
    parcel_id: str | None
    valid: bool
    geometry_type: str | None
    area_ha: float | None
    area_method: str | None
    utm_cross_check: dict[str, Any] | None
    perimeter_m: float | None
    centroid: dict[str, float] | None
    bounds_wgs84: list[float] | None
    vertex_count: int | None
    crs: dict[str, Any]
    errors: list[str]
    warnings: list[str]
    wkt_wgs84: str | None


class NdviSeasonIn(_Strict):
    season_id: str = SeasonId
    ndvi_mean: float | None = NdviValue
    ndvi_min: float | None = NdviValue
    ndvi_max: float | None = NdviValue
    ndvi_std: float | None = Field(default=None, ge=0, le=1)
    valid_observations: int | None = Field(default=None, ge=0, le=400)
    imputed: bool = False
    observation_date: str | None = Field(default=None, max_length=40, description="ISO-8601 observation date/timestamp")
    data_source: str | None = Field(default=None, max_length=120, description="Data-source provenance label")

    @field_validator("observation_date")
    @classmethod
    def _valid_obs_date(cls, v: str | None) -> str | None:
        return _validate_iso_timestamp(v)

    @model_validator(mode="after")
    def _order(self) -> "NdviSeasonIn":
        vals = (self.ndvi_min, self.ndvi_mean, self.ndvi_max)
        if any(v is not None for v in vals) and any(v is None for v in vals):
            raise ValueError("ndvi_min, ndvi_mean and ndvi_max must be given together (or all omitted)")
        if None not in vals and not (vals[0] - 1e-6 <= vals[1] <= vals[2] + 1e-6):
            raise ValueError("ndvi_min <= ndvi_mean <= ndvi_max must hold")
        return self


class CropSeasonIn(_Strict):
    season_id: str = SeasonId
    crop_type: CropType
    vigour_index: float | None = Field(default=None, ge=0, le=2, description="Omit to compute from NDVI")
    observation_date: str | None = Field(default=None, max_length=40)
    data_source: str | None = Field(default=None, max_length=120)

    @field_validator("observation_date")
    @classmethod
    def _valid_obs_date(cls, v: str | None) -> str | None:
        return _validate_iso_timestamp(v)


class WeatherSeasonIn(_Strict):
    season_id: str = SeasonId
    rainfall_mm: float | None = Field(default=None, ge=0, le=10_000)
    rainfall_normal_mm: float | None = Field(default=None, gt=0, le=10_000)
    rainfall_deviation_pct: float | None = Field(default=None, ge=-100, le=1_000)
    tmax_mean_c: float | None = Field(default=None, ge=-10, le=55)
    tmax_anomaly_c: float | None = Field(default=None, ge=-15, le=15)
    heat_stress_days: float | None = Field(default=None, ge=0, le=183)
    daily_tmax_c: list[float] | None = Field(default=None, min_length=1, max_length=200,
                                             description="Optional daily maxima; heat-stress days are calculated")
    drought_index: float | None = Field(default=None, ge=0, le=10)
    drought_severity_level: int | None = Field(default=None, ge=0, le=4)
    rainfall_imputed: bool = False
    rainfall_unit: Literal["mm"] = "mm"
    temperature_unit: Literal["celsius"] = "celsius"
    observation_date: str | None = Field(default=None, max_length=40)
    data_source: str | None = Field(default=None, max_length=120)

    @field_validator("observation_date")
    @classmethod
    def _valid_obs_date(cls, v: str | None) -> str | None:
        return _validate_iso_timestamp(v)


class IrrigationIn(_Strict):
    irrigation_available: bool
    irrigation_type: IrrigationType
    irrigation_reliability: float = Field(ge=0, le=1)
    irrigated_area_fraction: float = Field(ge=0, le=1)
    water_availability_index: float | None = Field(default=None, ge=0, le=1)
    seasonal_water_availability: dict[str, float] | None = None
    seasonal_water_stress: dict[str, float] | None = None
    irrigation_source: str | None = Field(default=None, max_length=120)
    observation_date: str | None = Field(default=None, max_length=40)
    data_source: str | None = Field(default=None, max_length=120)

    @field_validator("observation_date")
    @classmethod
    def _valid_obs_date(cls, v: str | None) -> str | None:
        return _validate_iso_timestamp(v)

    @field_validator("seasonal_water_stress")
    @classmethod
    def _valid_stress(cls, v: dict[str, float] | None) -> dict[str, float] | None:
        if v is not None:
            for season, val in v.items():
                if not 0.0 <= val <= 1.0:
                    raise ValueError(f"seasonal_water_stress[{season!r}] must be in [0, 1]")
        return v


class MarketIn(_Strict):
    distance_to_market_km: float | None = Field(default=None, ge=0, le=500)
    distance_to_paved_road_km: float | None = Field(default=None, ge=0, le=200)
    road_type: RoadType | None = None
    road_access_index: float | None = Field(default=None, ge=0, le=1)
    market_access_index: float | None = Field(default=None, ge=0, le=1)
    distance_to_market_method: Literal["road_network", "straight_line"] | None = Field(
        default=None, description="How distance_to_market_km was measured. The Phase 3 model was trained on "
                                  "road-network distance; integrated assessments require 'road_network'.")
    market_available: bool | None = Field(default=None, description="Whether an agricultural market is accessible")
    distance_unit: Literal["km"] = "km"
    observation_date: str | None = Field(default=None, max_length=40)
    data_source: str | None = Field(default=None, max_length=120)

    @field_validator("observation_date")
    @classmethod
    def _valid_obs_date(cls, v: str | None) -> str | None:
        return _validate_iso_timestamp(v)


class VegetationIndicatorsIn(_Strict):
    ndvi_seasons: list[NdviSeasonIn] | None = Field(default=None, min_length=1, max_length=10)
    crop_seasons: list[CropSeasonIn] | None = Field(default=None, min_length=1, max_length=10)
    ndvi_unit: Literal["ndvi_index"] = "ndvi_index"
    observation_date: str | None = Field(default=None, max_length=40)
    data_source: str | None = Field(default=None, max_length=120)

    @field_validator("observation_date")
    @classmethod
    def _valid_obs_date(cls, v: str | None) -> str | None:
        return _validate_iso_timestamp(v)


class WeatherIndicatorsIn(_Strict):
    weather_seasons: list[WeatherSeasonIn] | None = Field(default=None, min_length=1, max_length=10)
    rainfall_unit: Literal["mm"] = "mm"
    temperature_unit: Literal["celsius"] = "celsius"
    observation_date: str | None = Field(default=None, max_length=40)
    data_source: str | None = Field(default=None, max_length=120)

    @field_validator("observation_date")
    @classmethod
    def _valid_obs_date(cls, v: str | None) -> str | None:
        return _validate_iso_timestamp(v)


class DroughtWaterIndicatorsIn(_Strict):
    water_availability_index: float | None = Field(default=None, ge=0, le=1)
    seasonal_water_availability: dict[str, float] | None = None
    seasonal_water_stress: dict[str, float] | None = None
    observation_date: str | None = Field(default=None, max_length=40)
    data_source: str | None = Field(default=None, max_length=120)

    @field_validator("observation_date")
    @classmethod
    def _valid_obs_date(cls, v: str | None) -> str | None:
        return _validate_iso_timestamp(v)

    @field_validator("seasonal_water_stress")
    @classmethod
    def _valid_stress(cls, v: dict[str, float] | None) -> dict[str, float] | None:
        if v is not None:
            for season, val in v.items():
                if not 0.0 <= val <= 1.0:
                    raise ValueError(f"seasonal_water_stress[{season!r}] must be in [0, 1]")
        return v


class AgriculturalIndicatorsIn(_Strict):
    """Versioned agricultural indicator input payload (v1.0)."""

    schema_version: Literal["1.0"] = "1.0"
    data_source: str | None = Field(default=None, max_length=120)
    observation_timestamp: str | None = Field(default=None, max_length=40)
    vegetation: VegetationIndicatorsIn | None = None
    weather: WeatherIndicatorsIn | None = None
    drought_water: DroughtWaterIndicatorsIn | None = None
    irrigation: IrrigationIn | None = None
    market: MarketIn | None = None

    @field_validator("observation_timestamp")
    @classmethod
    def _valid_obs_ts(cls, v: str | None) -> str | None:
        return _validate_iso_timestamp(v)


class LoanTermsIn(_Strict):
    loan_to_sof_ratio: float = Field(gt=0, le=5)
    loan_amount_inr: float | None = Field(default=None, gt=0, le=1e9)
    loan_amount_per_ha: float | None = Field(default=None, gt=0, le=1_000_000)


class Sources(_Strict):
    ndvi: Literal["auto", "supplied", "synthetic", "raster"] = "auto"
    crop_history: SourceChoice = "auto"
    weather: SourceChoice = "auto"
    irrigation: SourceChoice = "auto"
    market: Literal["auto", "supplied", "synthetic", "vector"] = "auto"
    loan_terms: SourceChoice = "auto"


class IndicatorCalculateRequest(_Strict):
    parcel_id: str = ParcelId
    boundary_wkt: str | None = Field(default=None, min_length=1, max_length=200_000,
                                     description="Required unless the parcel exists in a configured provider")
    crs_epsg: int = Field(default=4326, ge=1024, le=999_999)
    declared_area_ha: float | None = Field(default=None, gt=0, le=10_000)
    soil_type: SoilType | None = None
    sources: Sources = Field(default_factory=Sources)
    ndvi_seasons: list[NdviSeasonIn] | None = Field(default=None, min_length=1, max_length=10)
    crop_seasons: list[CropSeasonIn] | None = Field(default=None, min_length=1, max_length=10)
    weather_seasons: list[WeatherSeasonIn] | None = Field(default=None, min_length=1, max_length=10)
    irrigation: IrrigationIn | None = None
    market: MarketIn | None = None
    loan_terms: LoanTermsIn | None = None
    include_model_input: bool = True

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [
        {"parcel_id": "SYN-PB-LDH-000001"},
        {"parcel_id": "SYN-PB-LDH-000001", "sources": {"ndvi": "synthetic", "market": "synthetic"},
         "loan_terms": {"loan_to_sof_ratio": 0.9, "loan_amount_inr": 95000}},
    ]})


class IndicatorResponse(BaseModel):
    parcel_id: str
    engine_version: str
    calculated_at_utc: str
    retrieval: str | None = None
    observation_seasons: list[str]
    geometry: dict[str, Any]
    parcel_area: dict[str, Any] | None = None
    indicators: dict[str, Any]
    static_attributes: dict[str, Any]
    data_quality: dict[str, Any]
    sources: list[dict[str, Any]]
    model_input: dict[str, Any] | None
    model_compatibility: dict[str, Any] | None = None
    limitations: list[str]


class IndicatorHealthResponse(BaseModel):
    status: Literal["ready", "degraded"]
    engine_version: str
    geometry_processing: bool
    providers: list[dict[str, Any]]
    real_data_sources_available: list[str]
    synthetic_data_sources_available: list[str]
    stored_results: int
