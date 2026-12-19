"""Translation of API request schemas into engine requests (shared by the indicator and assessment APIs)."""

from __future__ import annotations

from typing import Any

from app.indicators.engine import IndicatorRequest
from app.indicators.errors import IndicatorInputError
from app.indicators.irrigation import IrrigationRecord
from app.indicators.providers.base import LoanTerms
from app.indicators.seasons import SEASON_TYPE
from app.indicators.vegetation import CropSeason, SeasonNDVI
from app.indicators.weather import WeatherSeason, heat_stress_days
from app.schemas.indicators import IndicatorCalculateRequest


def _weather_season(w: Any) -> WeatherSeason:
    heat = w.heat_stress_days
    if w.daily_tmax_c is not None:
        if w.season_id not in SEASON_TYPE:
            raise IndicatorInputError([f"weather_seasons: unknown season {w.season_id!r}"])
        calc = heat_stress_days(w.daily_tmax_c, SEASON_TYPE[w.season_id])
        if heat is not None and heat != calc:
            raise IndicatorInputError([f"weather_seasons[{w.season_id}]: heat_stress_days {heat} contradicts "
                                       f"daily_tmax_c ({calc} days above threshold)"])
        heat = calc
    return WeatherSeason(w.season_id, w.rainfall_mm, w.rainfall_normal_mm, w.rainfall_deviation_pct, w.tmax_mean_c,
                         w.tmax_anomaly_c, heat, w.drought_index, w.drought_severity_level, w.rainfall_imputed)


def to_domain(req: IndicatorCalculateRequest, *, data_mode: str = "auto",
              indicator_metadata: dict[str, Any] | None = None) -> IndicatorRequest:
    irr = None
    if req.irrigation is not None:
        d = req.irrigation.model_dump()
        irr = IrrigationRecord(
            irrigation_available=d["irrigation_available"],
            irrigation_type=d["irrigation_type"],
            irrigation_reliability=d["irrigation_reliability"],
            irrigated_area_fraction=d["irrigated_area_fraction"],
            water_availability_index=d.get("water_availability_index"),
            seasonal_water_availability=d.get("seasonal_water_availability"),
        )
    return IndicatorRequest(
        parcel_id=req.parcel_id, boundary_wkt=req.boundary_wkt, crs_epsg=req.crs_epsg,
        declared_area_ha=req.declared_area_ha, soil_type=req.soil_type, sources=req.sources.model_dump(),
        data_mode=data_mode,
        indicator_metadata=indicator_metadata or {},
        ndvi_seasons=[SeasonNDVI(s.season_id, s.ndvi_mean, s.ndvi_min, s.ndvi_max, s.ndvi_std,
                                 valid_observations=s.valid_observations, imputed=s.imputed,
                                 status="ok" if s.ndvi_mean is not None else "insufficient_data")
                      for s in req.ndvi_seasons] if req.ndvi_seasons else None,
        crop_seasons=[CropSeason(c.season_id, c.crop_type, c.vigour_index) for c in req.crop_seasons]
        if req.crop_seasons else None,
        weather_seasons=[_weather_season(w) for w in req.weather_seasons] if req.weather_seasons else None,
        irrigation=irr,
        market=req.market.model_dump(exclude_none=True) if req.market else None,
        loan_terms=LoanTerms(**req.loan_terms.model_dump()) if req.loan_terms else None,
        include_model_input=req.include_model_input,
    )
