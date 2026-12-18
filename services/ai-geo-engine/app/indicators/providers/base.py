"""Provider interfaces and shared record types."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any

from shapely.geometry import Point
from shapely.geometry.base import BaseGeometry

from app.indicators.irrigation import IrrigationRecord
from app.indicators.vegetation import AcquisitionNDVI, CropSeason, SeasonNDVI
from app.indicators.weather import WeatherSeason


@dataclass
class ProviderInfo:
    name: str
    kind: str  # synthetic_records | ndvi_raster | vector_access
    domains: list[str]
    available: bool
    is_synthetic: bool | None
    detail: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ParcelRecord:
    """Static parcel reference data (never includes outcomes)."""

    parcel_id: str
    boundary_wkt: str
    crs_epsg: int
    soil_type: str | None
    declared_area_ha: float | None
    is_synthetic: bool
    # Added in Phase 11 for the agricultural-benchmark engine. Optional so other RecordProvider
    # implementations (e.g. a user-supplied source) can leave them None without breaking the contract.
    district_code: str | None = None
    state_code: str | None = None
    district_name: str | None = None
    state_name: str | None = None


@dataclass
class LoanTerms:
    """Proposed loan terms known at sanction review (no repayment or outcome information)."""

    loan_to_sof_ratio: float | None = None
    loan_amount_inr: float | None = None
    loan_amount_per_ha: float | None = None
    scale_of_finance_inr_ha: float | None = None
    financed_crop: str | None = None


class DataProvider(ABC):
    @abstractmethod
    def info(self) -> ProviderInfo: ...


class RecordProvider(DataProvider):
    """Per-parcel tabular records (e.g. the Phase 2 synthetic dataset)."""

    source_id: str
    is_synthetic: bool

    @abstractmethod
    def has_parcel(self, parcel_id: str) -> bool: ...

    @abstractmethod
    def parcel(self, parcel_id: str) -> ParcelRecord | None: ...

    @abstractmethod
    def ndvi_seasons(self, parcel_id: str) -> list[SeasonNDVI]: ...

    @abstractmethod
    def crop_seasons(self, parcel_id: str) -> list[CropSeason]: ...

    @abstractmethod
    def weather_seasons(self, parcel_id: str) -> list[WeatherSeason]: ...

    @abstractmethod
    def irrigation(self, parcel_id: str) -> IrrigationRecord | None: ...

    @abstractmethod
    def market(self, parcel_id: str) -> dict[str, Any] | None: ...

    @abstractmethod
    def loan_terms(self, parcel_id: str) -> LoanTerms | None: ...


class NDVIRasterSource(DataProvider):
    source_id: str
    is_synthetic: bool

    @abstractmethod
    def acquisitions(self, geometry_wgs84: BaseGeometry, season_ids: list[str]
                     ) -> dict[str, list[AcquisitionNDVI]]: ...


class AccessLayerSource(DataProvider):
    source_id: str
    is_synthetic: bool

    @abstractmethod
    def markets(self) -> list[tuple[str, Point]]: ...

    @abstractmethod
    def roads(self) -> list[tuple[str, str, BaseGeometry]]: ...
