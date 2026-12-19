"""Indicator orchestration: source resolution, calculation, provenance and data-quality summary.

Source resolution per domain (``auto``):

* NDVI           – request data > local raster catalog (if configured) > synthetic record > unavailable
* market access  – request data > local vector layers (if configured) > synthetic record > unavailable
* crop history, weather, irrigation, loan terms – request data > synthetic record > unavailable

A configured real source that cannot cover a parcel yields ``insufficient_data``; the engine never
falls back from a real source to synthetic values. A specific source can be forced per domain.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from app.indicators.errors import GeometryValidationError, IndicatorInputError, ParcelNotFoundError
from app.indicators.geometry import GeometryReport, analyse_geometry, centroid_point
from app.indicators.irrigation import IrrigationRecord, irrigation_indicators
from app.indicators.market import access_from_layers, access_from_record
from app.indicators.model_input import build_model_input, select_model_area
from app.indicators.provenance import (
    REAL_DECLARED_NOTICE,
    SYNTHETIC_NOTICE,
    USER_SUPPLIED_NOTICE,
    IndicatorGroup,
    Provenance,
    unavailable,
)
from app.indicators.providers.base import AccessLayerSource, LoanTerms, NDVIRasterSource, ProviderInfo, RecordProvider
from app.indicators.seasons import HISTORY_SEASONS, check_history_seasons
from app.indicators.store import IndicatorStore
from app.indicators.vegetation import CropSeason, SeasonNDVI, season_from_acquisitions, vegetation_indicators
from app.indicators.weather import WeatherSeason, weather_indicators

logger = logging.getLogger(__name__)

ENGINE_VERSION = "4.0.0"
Source = Literal["auto", "supplied", "synthetic", "raster", "vector"]
LIMITATIONS = [
    "Indicators summarise the five history seasons before the loan-sanction prediction point; the financed "
    "season is never used.",
    "Synthetic Phase 2 values are simulated proxies, not satellite, weather, irrigation-survey or road "
    "observations. No real Sentinel-2 imagery has been processed by this deployment unless a raster source "
    "declared as real appears in the provenance.",
    "Values supplied in requests are processed as given; their origin is not verified.",
    "Straight-line distances from vector layers under-state road distance used in training.",
    "Calculated results are cached in process memory only (lost on restart, not shared across workers).",
]


@dataclass
class IndicatorRequest:
    parcel_id: str
    boundary_wkt: str | None = None
    crs_epsg: int = 4326
    declared_area_ha: float | None = None
    soil_type: str | None = None
    sources: dict[str, Source] = field(default_factory=dict)
    data_mode: str = "auto"
    indicator_metadata: dict[str, Any] = field(default_factory=dict)
    ndvi_seasons: list[SeasonNDVI] | None = None
    crop_seasons: list[CropSeason] | None = None
    weather_seasons: list[WeatherSeason] | None = None
    irrigation: IrrigationRecord | None = None
    market: dict[str, Any] | None = None
    loan_terms: LoanTerms | None = None
    include_model_input: bool = True


class IndicatorEngine:
    def __init__(self, *, synthetic: RecordProvider | None = None, raster: NDVIRasterSource | None = None,
                 vector: AccessLayerSource | None = None, store: IndicatorStore | None = None,
                 min_area_ha: float = 0.01, max_area_ha: float = 100.0, min_valid_acquisitions: int = 3) -> None:
        self.synthetic = synthetic
        self.raster = raster
        self.vector = vector
        self.store = store if store is not None else IndicatorStore()
        self.min_area_ha, self.max_area_ha = min_area_ha, max_area_ha
        self.min_valid_acquisitions = min_valid_acquisitions

    # ── info ──────────────────────────────────────────────────────────────────

    def providers(self) -> list[ProviderInfo]:
        out = [ProviderInfo("request_payload", "user_supplied", ["all"], True, None,
                            "Seasonal data supplied in the calculate request (origin not verified)")]
        out += [p.info() for p in (self.synthetic, self.raster, self.vector) if p is not None]
        return out

    def health(self) -> dict[str, Any]:
        provs = [p.to_dict() for p in self.providers()]
        return {
            "status": "ready" if all(p["available"] for p in provs) else "degraded",
            "engine_version": ENGINE_VERSION, "geometry_processing": True,
            "providers": provs,
            "real_data_sources_available": [p["name"] for p in provs if p["available"] and p["is_synthetic"] is False],
            "synthetic_data_sources_available": [p["name"] for p in provs if p["available"] and p["is_synthetic"]],
            "stored_results": len(self.store),
        }

    def _syn(self, parcel_id: str) -> bool:
        return self.synthetic is not None and self.synthetic.has_parcel(parcel_id)

    # ── geometry ──────────────────────────────────────────────────────────────

    def validate_geometry(self, wkt: str, crs_epsg: int = 4326, declared_area_ha: float | None = None
                          ) -> GeometryReport:
        return analyse_geometry(wkt, crs_epsg, min_area_ha=self.min_area_ha, max_area_ha=self.max_area_ha,
                                declared_area_ha=declared_area_ha)

    def _geometry(self, req: IndicatorRequest) -> tuple[GeometryReport, Provenance]:
        if req.boundary_wkt:
            rep = self.validate_geometry(req.boundary_wkt, req.crs_epsg, req.declared_area_ha)
            prov = Provenance("request_payload", "user_supplied", None, "calculated_from_supplied",
                              notes=[USER_SUPPLIED_NOTICE])
        elif req.data_mode != "real_supplied" and self._syn(req.parcel_id):
            rec = self.synthetic.parcel(req.parcel_id)
            rep = self.validate_geometry(rec.boundary_wkt, rec.crs_epsg, rec.declared_area_ha)
            prov = Provenance(self.synthetic.source_id, "synthetic", True, "calculated_from_recorded",
                              notes=["Synthetic parcel boundary (rotated rectangle generated in Phase 2). Phase 2 "
                                     "sized it with a spherical 111,320 m/degree approximation, so its geodesic "
                                     "area is ~0.5% below the recorded farm_area_ha.", SYNTHETIC_NOTICE])
        else:
            raise GeometryValidationError([f"boundary_wkt is required: parcel {req.parcel_id!r} has no stored "
                                           "boundary in any configured provider"])
        if not rep.valid:
            raise GeometryValidationError(rep.errors)
        prov.coverage = {"area_ha": rep.area_ha, "area_method": rep.area_method}
        return rep, prov

    def parcel_area(self, req: IndicatorRequest, geom: GeometryReport) -> dict[str, Any]:
        """Geodesic, recorded and model areas (see ``select_model_area``)."""
        rec = self.synthetic.parcel(req.parcel_id) if (req.data_mode != "real_supplied" and self._syn(req.parcel_id)) else None
        recorded = rec.declared_area_ha if rec else None
        area, basis = select_model_area(geodesic_area_ha=geom.area_ha, recorded_area_ha=recorded,
                                        boundary_supplied=bool(req.boundary_wkt))
        diff = round((geom.area_ha / recorded - 1) * 100, 3) if recorded and geom.area_ha else None
        return {"geodesic_area_ha": geom.area_ha, "recorded_area_ha": recorded, "model_area_ha": area,
                "model_area_basis": basis, "geodesic_vs_recorded_pct": diff,
                "recorded_area_source": self.synthetic.source_id if rec else None}

    def knows_parcel(self, parcel_id: str) -> bool:
        """True if a configured record provider holds this parcel (boundary and records)."""
        return self._syn(parcel_id)

    def parcel_record(self, parcel_id: str) -> Any | None:
        """Return the ParcelRecord the configured record provider holds, or None.

        Agricultural-intelligence (benchmarks) uses this to look up district_code when the Phase 2 synthetic
        provider holds the parcel. The method itself returns None when no record provider is configured or the
        parcel is not held, so callers never need to catch exceptions.
        """
        if self.synthetic is None or not self.synthetic.has_parcel(parcel_id):
            return None
        return self.synthetic.parcel(parcel_id)

    # ── provenance helpers ────────────────────────────────────────────────────

    def _syn_prov(self, method: str = "calculated_from_recorded", **kw: Any) -> Provenance:
        return Provenance(self.synthetic.source_id, "synthetic", True, method, notes=[SYNTHETIC_NOTICE], **kw)

    @staticmethod
    def _sup_prov(method: str = "calculated_from_supplied", **kw: Any) -> Provenance:
        return Provenance("request_payload", "user_supplied", None, method, notes=[USER_SUPPLIED_NOTICE], **kw)

    @staticmethod
    def _declared(source_id: str, is_synthetic: bool, **kw: Any) -> Provenance:
        return Provenance(source_id, "synthetic" if is_synthetic else "real_declared", is_synthetic, "calculated",
                          notes=[SYNTHETIC_NOTICE if is_synthetic else REAL_DECLARED_NOTICE], **kw)

    def _choose(self, req: IndicatorRequest, domain: str, supplied: Any, extra: str | None = None,
                extra_available: bool = False) -> str | None:
        choice = req.sources.get(domain, "auto")
        if req.data_mode == "synthetic_demonstration":
            if domain != "loan_terms":
                if supplied is not None:
                    raise IndicatorInputError([f"Supplied {domain} data is not allowed in synthetic_demonstration mode; "
                                               "synthetic records cannot be overridden"])
                if choice in ("supplied", "raster", "vector"):
                    raise IndicatorInputError([f"sources.{domain}={choice!r} is not allowed in synthetic_demonstration mode"])
            if not self._syn(req.parcel_id):
                raise IndicatorInputError([f"synthetic_demonstration mode requires a synthetic parcel, but "
                                           f"{req.parcel_id!r} is not in the synthetic dataset"])
            return "supplied" if domain == "loan_terms" and supplied is not None else "synthetic"
        if req.data_mode == "real_supplied":
            if choice == "synthetic":
                raise IndicatorInputError([f"sources.{domain}='synthetic' is not allowed in real_supplied mode"])
            if choice == "supplied" and supplied is None:
                raise IndicatorInputError([f"sources.{domain}='supplied' but no {domain} data was supplied"])
            if choice in ("raster", "vector") and choice != extra:
                raise IndicatorInputError([f"sources.{domain}={choice!r} is not valid for {domain}"])
            if choice in ("raster", "vector") and not extra_available:
                raise IndicatorInputError([f"sources.{domain}={choice!r} requested but that provider is not configured"])
            if choice in ("raster", "vector"):
                return choice
            if supplied is not None:
                return "supplied"
            if extra and extra_available:
                return extra
            return None

        if choice == "auto":
            if supplied is not None:
                return "supplied"
            if extra and extra_available:
                return extra
            return "synthetic" if self._syn(req.parcel_id) else None
        if choice == "supplied" and supplied is None:
            raise IndicatorInputError([f"sources.{domain}='supplied' but no {domain} data was supplied"])
        if choice == "synthetic" and not self._syn(req.parcel_id):
            raise IndicatorInputError([f"sources.{domain}='synthetic' but parcel {req.parcel_id!r} is not in the "
                                       "synthetic dataset"])
        if choice in ("raster", "vector") and choice != extra:
            raise IndicatorInputError([f"sources.{domain}={choice!r} is not valid for {domain}"])
        if choice in ("raster", "vector") and not extra_available:
            raise IndicatorInputError([f"sources.{domain}={choice!r} requested but that provider is not configured"])
        return choice

    # ── domains ───────────────────────────────────────────────────────────────

    def _vegetation(self, req: IndicatorRequest, geom: GeometryReport) -> IndicatorGroup:
        raster_ok = self.raster is not None and getattr(self.raster, "available", False)
        nsrc = self._choose(req, "ndvi", req.ndvi_seasons, "raster", raster_ok)
        csrc = self._choose(req, "crop_history", req.crop_seasons)
        if nsrc is None and csrc is None:
            return unavailable("vegetation", "No NDVI or crop-history source available for this parcel; supply "
                                             "ndvi_seasons and crop_seasons or configure an NDVI raster catalog")
        details: dict[str, Any] = {}
        ndvi: list[SeasonNDVI] = []
        if nsrc == "supplied":
            ndvi = req.ndvi_seasons or []
            nprov = self._sup_prov(observation_period=[s.season_id for s in ndvi])
        elif nsrc == "raster":
            acq = self.raster.acquisitions(geom.geometry, list(HISTORY_SEASONS))
            ndvi = [season_from_acquisitions(s, acq.get(s, []), self.min_valid_acquisitions) for s in HISTORY_SEASONS]
            dates = sorted(a.acquisition_date for v in acq.values() for a in v if a.acquisition_date)
            nprov = self._declared(self.raster.source_id, self.raster.is_synthetic,
                                   observation_period=list(HISTORY_SEASONS) + ([f"{dates[0]}..{dates[-1]}"]
                                                                               if dates else []))
            details["raster_acquisitions"] = {s: [a.to_dict() for a in v] for s, v in acq.items()}
        elif nsrc == "synthetic":
            ndvi = self.synthetic.ndvi_seasons(req.parcel_id)
            nprov = self._syn_prov(observation_period=list(HISTORY_SEASONS))
            nprov.notes.append("Synthetic NDVI proxy: per-season statistics of simulated cloud-masked acquisitions; "
                               "not derived from satellite imagery")
        else:
            nprov = None
        crops: list[CropSeason] = []
        cprov = None
        if csrc == "supplied":
            crops = req.crop_seasons or []
            cprov = self._sup_prov("supplied", observation_period=[c.season_id for c in crops])
        elif csrc == "synthetic":
            crops = self.synthetic.crop_seasons(req.parcel_id)
            if nsrc != "synthetic":  # recorded vigour belongs to synthetic NDVI; recompute from the chosen NDVI
                crops = [CropSeason(c.season_id, c.crop_type) for c in crops]
            cprov = self._syn_prov("recorded", observation_period=list(HISTORY_SEASONS))
        problems = []
        if ndvi:
            problems += check_history_seasons([s.season_id for s in ndvi], "ndvi_seasons")
        if crops:
            problems += check_history_seasons([c.season_id for c in crops], "crop_seasons")
        if problems and (nsrc == "supplied" or csrc == "supplied"):
            raise IndicatorInputError(problems)
        res = vegetation_indicators(ndvi, crops)
        primary = nprov or cprov
        if nprov is not None:
            per = {s.season_id: {"status": s.status, "valid_observations": s.valid_observations,
                                 "scheduled_observations": s.scheduled_observations, "imputed": s.imputed}
                   for s in ndvi}
            nprov.coverage = {"seasons": per}
            nprov.coverage_sufficient = all(s.available for s in ndvi) and len(ndvi) == len(HISTORY_SEASONS)
        if res.imputed_items:
            primary.imputed = True
            primary.imputed_items = res.imputed_items
            primary.imputation_method = ("Phase 2 hierarchical median imputation within the synthetic dataset"
                                         if nsrc == "synthetic" else "supplied as imputed")
        related = [cprov] if (cprov is not None and primary is not cprov) else []
        status = res.status if nprov is not None else "insufficient_data"
        msgs = res.messages + ([] if nprov is not None else ["No NDVI source available: NDVI features unavailable"])
        return IndicatorGroup("vegetation", status, res.values, primary, msgs, res.seasons, related, details)

    def _weather(self, req: IndicatorRequest) -> IndicatorGroup:
        src = self._choose(req, "weather", req.weather_seasons)
        if src is None:
            return unavailable("weather_drought", "No weather source available for this parcel; supply "
                                                  "weather_seasons")
        if src == "supplied":
            seasons = req.weather_seasons or []
            problems = check_history_seasons([s.season_id for s in seasons], "weather_seasons")
            if problems:
                raise IndicatorInputError(problems)
            prov = self._sup_prov(observation_period=[s.season_id for s in seasons])
        else:
            seasons = self.synthetic.weather_seasons(req.parcel_id)
            prov = self._syn_prov(observation_period=list(HISTORY_SEASONS))
            prov.notes.append("Synthetic seasonal weather and regional drought index; not station or gridded "
                              "observations")
        res = weather_indicators(seasons)
        prov.coverage = {"seasons_with_rainfall": sum(s.rainfall_mm is not None for s in seasons),
                         "seasons": len(seasons)}
        prov.coverage_sufficient = res.status == "ok"
        if res.imputed_items:
            prov.imputed, prov.imputed_items = True, res.imputed_items
            prov.imputation_method = ("Phase 2 district x season median within the synthetic dataset"
                                      if src == "synthetic" else "supplied as imputed")
        return IndicatorGroup("weather_drought", res.status, res.values, prov, res.messages, res.seasons,
                              details={"calculated": res.calculated_items})

    def _irrigation(self, req: IndicatorRequest) -> IndicatorGroup:
        src = self._choose(req, "irrigation", req.irrigation)
        if src is None:
            return unavailable("irrigation", "No irrigation record available for this parcel; supply irrigation")
        if src == "supplied":
            rec = req.irrigation
            prov = self._sup_prov("supplied", observation_period=["static at prediction point"])
        else:
            rec = self.synthetic.irrigation(req.parcel_id)
            prov = self._syn_prov("recorded", observation_period=list(HISTORY_SEASONS))
            prov.notes.append("Synthetic irrigation record; not a verified irrigation survey or registry entry")
        res = irrigation_indicators(rec)
        if res.status == "invalid" and src == "supplied":
            raise IndicatorInputError(res.messages)
        prov.coverage_sufficient = res.status == "ok"
        if res.calculated_items:
            prov.method = "calculated_from_supplied" if src == "supplied" else "calculated_from_recorded"
        return IndicatorGroup("irrigation", res.status, res.values, prov, res.messages, res.seasons,
                              details={"calculated": res.calculated_items})

    def _market(self, req: IndicatorRequest, geom: GeometryReport) -> IndicatorGroup:
        vector_ok = self.vector is not None and getattr(self.vector, "available", False)
        src = self._choose(req, "market", req.market, "vector", vector_ok)
        if src is None:
            return unavailable("market_access", "No market-access source available for this parcel; supply market "
                                                "values or configure market/road GeoJSON layers")
        if src == "vector":
            res = access_from_layers(centroid_point(geom), self.vector.markets(), self.vector.roads())
            prov = self._declared(self.vector.source_id, self.vector.is_synthetic,
                                  observation_period=["layer snapshot (date per layer metadata)"])
        elif src == "supplied":
            res = access_from_record(req.market or {})
            if res.status == "invalid":
                raise IndicatorInputError(res.messages)
            prov = self._sup_prov("supplied", observation_period=["static at prediction point"])
        else:
            res = access_from_record(self.synthetic.market(req.parcel_id))
            prov = self._syn_prov("recorded", observation_period=["synthetic record (no observation date)"])
            prov.notes.append("Synthetic market-access record; no real market locations or road network were used")
        if src == "vector":
            method, definition = "straight_line", "geodesic straight line from the parcel centroid (vector layers)"
        elif src == "supplied":
            method = (req.market or {}).get("distance_to_market_method") or "unspecified"
            definition = f"declared by the caller as {method} (unverified)"
        else:
            method, definition = "road_network", "synthetic road distance (Phase 2 training definition)"
        res.details.update(distance_to_market_method=method, distance_to_market_definition=definition)
        prov.coverage = {"centroid": {"lon": geom.centroid_lon, "lat": geom.centroid_lat},
                         "distance_to_market_method": method}
        prov.coverage_sufficient = res.status == "ok"
        return IndicatorGroup("market_access", res.status, res.values, prov, res.messages, details=res.details)

    def _loan(self, req: IndicatorRequest) -> tuple[LoanTerms | None, Provenance | None]:
        src = self._choose(req, "loan_terms", req.loan_terms)
        if src == "supplied":
            return req.loan_terms, self._sup_prov("supplied", observation_period=["proposed terms at sanction"])
        if src == "synthetic":
            return self.synthetic.loan_terms(req.parcel_id), self._syn_prov(
                "recorded", observation_period=["synthetic proposed terms at sanction (no outcome data)"])
        return None, None

    def _soil(self, req: IndicatorRequest) -> tuple[str | None, Provenance | None]:
        if req.soil_type:
            return req.soil_type, self._sup_prov("supplied")
        if req.data_mode != "real_supplied" and self._syn(req.parcel_id):
            return self.synthetic.parcel(req.parcel_id).soil_type, self._syn_prov("recorded")
        return None, None

    # ── public API ────────────────────────────────────────────────────────────

    def calculate(self, req: IndicatorRequest, *, store: bool = True) -> dict[str, Any]:
        geom, gprov = self._geometry(req)
        groups = [self._vegetation(req, geom), self._weather(req), self._irrigation(req), self._market(req, geom)]
        soil, soil_prov = self._soil(req)
        loan, loan_prov = self._loan(req)
        values: dict[str, Any] = {}
        for g in groups:
            values.update(g.values)

        area = self.parcel_area(req, geom)
        model_input = None
        if req.include_model_input:
            model_input = build_model_input(values, soil_type=soil, loan=loan, area_ha=area["model_area_ha"],
                                            area_basis=area["model_area_basis"])

        provs = [gprov] + [g.provenance for g in groups if g.provenance] + \
            [p for g in groups for p in g.related_sources] + [p for p in (soil_prov, loan_prov) if p]
        imputed = [f"{g.name}:{i}" for g in groups if g.provenance for i in g.provenance.imputed_items]
        status = "complete" if all(g.status == "ok" for g in groups) else "partial"
        result = {
            "parcel_id": req.parcel_id,
            "engine_version": ENGINE_VERSION,
            "calculated_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "observation_seasons": list(HISTORY_SEASONS),
            "geometry": {**geom.to_dict(), "provenance": gprov.to_dict()},
            "parcel_area": area,
            "indicators": {g.name: g.to_dict() for g in groups},
            "static_attributes": {
                "soil_type": {"value": soil, "provenance": soil_prov.to_dict() if soil_prov else None},
                "loan_terms": {"value": loan.__dict__ if loan else None,
                               "provenance": loan_prov.to_dict() if loan_prov else None},
            },
            "data_quality": {
                "overall_status": status,
                "group_status": {g.name: g.status for g in groups},
                "uses_synthetic_data": any(p.is_synthetic for p in provs),
                "uses_real_declared_data": any(p.source_type == "real_declared" for p in provs),
                "uses_unverified_supplied_data": any(p.source_type == "user_supplied" for p in provs),
                "imputed_values": imputed,
                "insufficient_coverage": [g.name for g in groups if g.provenance and not g.provenance.coverage_sufficient],
                "messages": [f"{g.name}: {m}" for g in groups for m in g.messages] + geom.warnings,
            },
            "sources": sorted({(p.source_id, p.source_type, p.is_synthetic) for p in provs},
                              key=lambda t: t[0]),
            "model_input": model_input,
            "limitations": LIMITATIONS,
        }
        result["sources"] = [{"source_id": s, "source_type": t, "is_synthetic": syn} for s, t, syn in result["sources"]]
        if store:
            self.store.put(req.parcel_id, result)
        return result

    def get(self, parcel_id: str) -> tuple[dict[str, Any], str]:
        """Stored result, or a fresh calculation from the synthetic provider record."""
        stored = self.store.get(parcel_id)
        if stored is not None:
            return stored, "stored_result"
        if self._syn(parcel_id):
            return self.calculate(IndicatorRequest(parcel_id=parcel_id)), "calculated_from_provider_record"
        raise ParcelNotFoundError(f"No stored indicators and no provider record for parcel {parcel_id!r}")
