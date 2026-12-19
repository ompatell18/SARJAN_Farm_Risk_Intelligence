"""Phase 2 synthetic dataset as an indicator data provider.

Everything returned by this provider is **synthetic** and labelled as such. The dataset manifest
must declare ``synthetic: true`` and every raw table is verified against its manifest SHA-256.

Missing raw values (NDVI seasons without enough clear simulated acquisitions, simulated rain-gauge
gaps, unobserved crop vigour) are filled with the *same* hierarchical median imputation Phase 2
used to build the training features, and every filled value is flagged ``imputed``. This keeps the
engine's output for synthetic parcels identical to the Phase 3 training features. This imputation
is applied only inside the synthetic dataset; it is never used to fill gaps in real data.

Outcome columns (days past due, restructuring, target) are never loaded.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from pathlib import Path
from typing import Any

import pandas as pd

from app.datasets.synthetic import reference as ref
from app.datasets.synthetic.features import _impute_hierarchical
from app.indicators.errors import ProviderError
from app.indicators.irrigation import IrrigationRecord
from app.indicators.providers.base import LoanTerms, ParcelRecord, ProviderInfo, RecordProvider
from app.indicators.vegetation import CropSeason, SeasonNDVI
from app.indicators.weather import WeatherSeason

logger = logging.getLogger(__name__)

RAW_TABLES = ("parcels", "crop_history", "seasonal_ndvi", "weather_seasonal", "irrigation", "market_access",
              "credit_outcomes")
#: sanction-time loan columns only – outcome columns are never read
LOAN_COLUMNS = ["parcel_id", "loan_amount_inr", "loan_to_sof_ratio", "scale_of_finance_inr_ha", "financed_crop"]
NDVI_LEVELS = [["district_code", "season_index", "crop_type"], ["district_code", "season_index"], ["season_index"]]
RAIN_LEVELS = [["district_code", "season_index"], ["season_index"]]
IMPUTATION_NOTE = ("Phase 2 hierarchical median imputation within the synthetic dataset "
                   "(district x season x crop -> district x season -> season)")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _f(v: Any) -> float | None:
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v)


def _group_records(df: pd.DataFrame) -> dict[str, list[dict]]:
    """parcel_id -> season-ordered list of row dicts (one bulk conversion; per-group to_dict is slow)."""
    out: dict[str, list[dict]] = {}
    for rec in df.sort_values(["parcel_id", "season_index"], kind="stable").to_dict("records"):
        out.setdefault(rec["parcel_id"], []).append(rec)
    return out


class SyntheticPhase2Provider(RecordProvider):
    is_synthetic = True

    def __init__(self, dataset_dir: str | Path) -> None:
        self.dataset_dir = Path(dataset_dir)
        self.source_id = f"kshetrapal_phase2_synthetic:{self.dataset_dir.name}"
        self.error: str | None = None
        self.manifest: dict[str, Any] = {}
        self._loaded = False
        self._parcels: dict[str, dict] = {}
        self._crops: dict[str, list[dict]] = {}
        self._ndvi: dict[str, list[dict]] = {}
        self._weather: dict[str, list[dict]] = {}
        self._irr: dict[str, dict] = {}
        self._market: dict[str, dict] = {}
        self._loans: dict[str, dict] = {}

    # ── loading ───────────────────────────────────────────────────────────────

    def load(self) -> bool:
        try:
            self._load()
            self._loaded, self.error = True, None
            logger.info("Synthetic indicator provider loaded %d parcels from %s", len(self._parcels),
                        self.dataset_dir)
        except (ProviderError, OSError, ValueError, KeyError) as exc:
            self._loaded, self.error = False, str(exc)
            logger.warning("Synthetic indicator provider unavailable: %s", exc)
        return self._loaded

    @property
    def available(self) -> bool:
        return self._loaded

    def _read(self, table: str, columns: list[str] | None = None) -> pd.DataFrame:
        rel = f"raw/{table}.parquet"
        path = self.dataset_dir / rel
        entry = self.manifest.get("files", {}).get(rel)
        if not path.exists() or entry is None:
            raise ProviderError(f"{rel} missing from {self.dataset_dir} or its manifest")
        if _sha256(path) != entry["sha256"]:
            raise ProviderError(f"{rel} does not match its manifest SHA-256 (dataset modified)")
        return pd.read_parquet(path, columns=columns)

    def _load(self) -> None:
        mpath = self.dataset_dir / "manifest.json"
        if not mpath.exists():
            raise ProviderError(f"No synthetic dataset manifest at {mpath}")
        self.manifest = json.loads(mpath.read_text(encoding="utf-8"))
        if self.manifest.get("synthetic") is not True:
            raise ProviderError("Dataset manifest does not declare synthetic: true; refusing to label it")
        parcels = self._read("parcels", ["parcel_id", "state", "state_code", "district", "district_code",
                                         "soil_type", "farm_area_ha", "boundary_wkt", "crs_epsg"])
        district = parcels[["parcel_id", "district_code"]]
        crops = self._read("crop_history", ["record_id", "parcel_id", "season_index", "season_id", "crop_type",
                                            "is_fallow", "crop_vigour_index"])
        ndvi = self._read("seasonal_ndvi", ["record_id", "parcel_id", "season_index", "season_id",
                                            "ndvi_obs_scheduled", "ndvi_obs_valid", "ndvi_mean", "ndvi_min",
                                            "ndvi_max", "ndvi_std", "source"])
        weather = self._read("weather_seasonal", ["parcel_id", "season_index", "season_id", "rainfall_normal_mm",
                                                  "rainfall_mm", "rainfall_deviation_pct", "tmax_mean_c",
                                                  "tmax_anomaly_c", "heat_stress_days", "drought_index",
                                                  "drought_severity_level", "water_availability_index"])
        irr = self._read("irrigation")
        market = self._read("market_access")
        loans = self._read("credit_outcomes", LOAN_COLUMNS)

        # NDVI + vigour imputation exactly as Phase 2 features.py (flags kept).
        s = ndvi.merge(crops[["record_id", "crop_type", "crop_vigour_index", "is_fallow"]], on="record_id") \
            .merge(district, on="parcel_id")
        s["ndvi_imputed"] = s["ndvi_mean"].isna()
        for c in ("ndvi_mean", "ndvi_min", "ndvi_max", "ndvi_std"):
            s[f"{c}_filled"] = _impute_hierarchical(s, c, NDVI_LEVELS)
        cropped = ~s["is_fallow"].astype(bool)
        s["vigour_imputed"] = cropped & s["crop_vigour_index"].isna()
        vig = _impute_hierarchical(s[cropped], "crop_vigour_index", NDVI_LEVELS)
        s["vigour_filled"] = float("nan")
        s.loc[vig.index, "vigour_filled"] = vig

        w = weather.merge(district, on="parcel_id")
        w["rain_imputed"] = w["rainfall_deviation_pct"].isna()
        w["dev_filled"] = _impute_hierarchical(w, "rainfall_deviation_pct", RAIN_LEVELS)

        self._parcels = {r["parcel_id"]: r for r in parcels.to_dict("records")}
        self._ndvi = _group_records(s)
        self._weather = _group_records(w)
        self._irr = {r["parcel_id"]: r for r in irr.to_dict("records")}
        self._market = {r["parcel_id"]: r for r in market.to_dict("records")}
        self._loans = {r["parcel_id"]: r for r in loans.to_dict("records")}

    def info(self) -> ProviderInfo:
        return ProviderInfo(
            name=self.source_id, kind="synthetic_records",
            domains=["geometry", "crop_history", "ndvi", "weather", "drought", "irrigation", "market_access",
                     "loan_terms"],
            available=self._loaded, is_synthetic=True,
            detail=self.error or f"{len(self._parcels)} synthetic parcels (SYNTHETIC proxy values, not observations)",
            metadata={"dataset_dir": str(self.dataset_dir), "dataset_name": self.manifest.get("dataset_name"),
                      "generator_version": self.manifest.get("generator_version")} if self._loaded else {},
        )

    # ── records ───────────────────────────────────────────────────────────────

    def has_parcel(self, parcel_id: str) -> bool:
        return self._loaded and parcel_id in self._parcels

    def parcel(self, parcel_id: str) -> ParcelRecord | None:
        p = self._parcels.get(parcel_id) if self._loaded else None
        if p is None:
            return None
        return ParcelRecord(parcel_id, p["boundary_wkt"], int(p["crs_epsg"]), p["soil_type"],
                            float(p["farm_area_ha"]), True,
                            district_code=p.get("district_code"), state_code=p.get("state_code"),
                            district_name=p.get("district"), state_name=p.get("state"))

    def ndvi_seasons(self, parcel_id: str) -> list[SeasonNDVI]:
        out = []
        for r in self._ndvi.get(parcel_id, []):
            imp = bool(r["ndvi_imputed"])
            out.append(SeasonNDVI(
                r["season_id"], _f(r["ndvi_mean_filled"]), _f(r["ndvi_min_filled"]), _f(r["ndvi_max_filled"]),
                _f(r["ndvi_std_filled"]), valid_observations=int(r["ndvi_obs_valid"]),
                scheduled_observations=int(r["ndvi_obs_scheduled"]), imputed=imp,
                reason=f"insufficient simulated clear acquisitions; {IMPUTATION_NOTE}" if imp else None))
        return out

    def crop_seasons(self, parcel_id: str) -> list[CropSeason]:
        return [CropSeason(r["season_id"], r["crop_type"],
                           None if r["crop_type"] == ref.FALLOW else _f(r["vigour_filled"]),
                           bool(r["vigour_imputed"]))
                for r in self._ndvi.get(parcel_id, [])]

    def weather_seasons(self, parcel_id: str) -> list[WeatherSeason]:
        out = []
        for r in self._weather.get(parcel_id, []):
            imp = bool(r["rain_imputed"])
            out.append(WeatherSeason(
                r["season_id"], rainfall_mm=_f(r["rainfall_mm"]), rainfall_normal_mm=_f(r["rainfall_normal_mm"]),
                rainfall_deviation_pct=_f(r["dev_filled"]), tmax_mean_c=_f(r["tmax_mean_c"]),
                tmax_anomaly_c=_f(r["tmax_anomaly_c"]), heat_stress_days=_f(r["heat_stress_days"]),
                drought_index=_f(r["drought_index"]), drought_severity_level=int(r["drought_severity_level"]),
                rainfall_imputed=imp))
        return out

    def seasonal_water_availability(self, parcel_id: str) -> dict[str, float]:
        return {r["season_id"]: float(r["water_availability_index"]) for r in self._weather.get(parcel_id, [])}

    def irrigation(self, parcel_id: str) -> IrrigationRecord | None:
        r = self._irr.get(parcel_id)
        if r is None:
            return None
        return IrrigationRecord(bool(r["irrigation_available"]), r["irrigation_type"],
                                float(r["irrigation_reliability"]), float(r["irrigated_area_fraction"]),
                                float(r["water_availability_index"]), self.seasonal_water_availability(parcel_id))

    def market(self, parcel_id: str) -> dict[str, Any] | None:
        r = self._market.get(parcel_id)
        return None if r is None else {k: r[k] for k in ("distance_to_market_km", "distance_to_paved_road_km",
                                                         "road_type", "road_access_index", "market_access_index")}

    def loan_terms(self, parcel_id: str) -> LoanTerms | None:
        r = self._loans.get(parcel_id)
        if r is None:
            return None
        return LoanTerms(loan_to_sof_ratio=float(r["loan_to_sof_ratio"]), loan_amount_inr=float(r["loan_amount_inr"]),
                         scale_of_finance_inr_ha=float(r["scale_of_finance_inr_ha"]),
                         financed_crop=r["financed_crop"])
