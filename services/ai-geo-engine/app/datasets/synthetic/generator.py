"""Synthetic agricultural parcel, crop, weather and credit-outcome generator.

Everything produced here is synthetic. No real borrower, client or satellite
observation is used. See ``docs/03-data-and-ml/synthetic_dataset_methodology.md``.

Design notes
------------
* Independent random streams (``numpy.random.SeedSequence.spawn``) per component
  keep the output reproducible for a given seed and configuration.
* Five *history* seasons are exported. A sixth *outcome* season (the season the
  synthetic loan finances) is simulated internally only; its weather shock
  drives the label but is never exported as a feature (prevents target leakage).
* Latent farm-level factors (soil quality, management quality) influence both
  observable indicators and the label, but are never exported. Observable
  indicators therefore only partially explain the label, as in real lending.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

from app.datasets.synthetic import reference as ref
from app.datasets.synthetic.config import SyntheticDatasetConfig

N_SEASONS_TOTAL = 6  # 5 history + 1 outcome (internal only)

# Fixed coefficients of the observable part of the synthetic risk logit.
# Documented in docs/03-data-and-ml/synthetic_dataset_methodology.md.
TARGET_COEFFICIENTS: dict[str, float] = {
    "vigour_mean_5s": -3.5,  # per unit below 0.90 reference
    "vigour_trend_slope": -8.7,
    "vigour_std_5s": 4.35,
    "no_irrigation": 0.80,
    "water_availability_index": -0.87,
    "drought_exposure_seasons": 0.435,
    "rainfall_dev_std_pct": 0.0175,
    "log_market_distance": 0.58,
    "road_access_index": -0.51,
    "loan_to_sof_ratio": 2.05,
    "over_leverage_kink": 0.87,  # extra slope above ratio 1.15
    "monocrop": 0.36,
    "fallow_seasons": 0.22,
    "drought_x_rainfed": 0.51,  # interaction: >=2 drought seasons and no irrigation
}
LATENT_COEFFICIENTS: dict[str, float] = {"management": -0.35, "soil_quality": -0.15}
OUTCOME_SHOCK_COEFFICIENT = 0.40
RESTRUCTURE_SHARE_OF_HIGH_RISK = 0.30


@dataclass
class SyntheticDataset:
    """In-memory synthetic dataset, grouped by storage layer."""

    config: SyntheticDatasetConfig
    seasons: pd.DataFrame
    raw: dict[str, pd.DataFrame]
    interim: dict[str, pd.DataFrame]
    processed: dict[str, pd.DataFrame]
    feature_columns: list[str]
    target_column: str = "target_high_risk"
    # Generator diagnostics (not exported as features): observable logit etc.
    diagnostics: dict[str, np.ndarray] = field(default_factory=dict)

    def all_tables(self) -> dict[str, tuple[str, pd.DataFrame]]:
        tables: dict[str, tuple[str, pd.DataFrame]] = {}
        for layer, group in (("raw", self.raw), ("interim", self.interim), ("processed", self.processed)):
            for name, df in group.items():
                tables[name] = (layer, df)
        return tables


# ── helpers ───────────────────────────────────────────────────────────────────


def _categorical_draw(rng: np.random.Generator, probs: np.ndarray) -> np.ndarray:
    """Vectorised draw of one category index per row from a (n, k) probability matrix."""
    probs = probs / probs.sum(axis=1, keepdims=True)
    cum = probs.cumsum(axis=1)
    u = rng.random(probs.shape[0])[:, None]
    idx = (cum < u).sum(axis=1)
    return np.minimum(idx, probs.shape[1] - 1)


def _weights_vector(weights: dict[str, float], categories: tuple[str, ...]) -> np.ndarray:
    return np.array([weights.get(c, 0.0) for c in categories], dtype=float)


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def build_seasons(start_year: int) -> pd.DataFrame:
    rows = []
    for i in range(N_SEASONS_TOTAL):
        year = start_year + i // 2
        if i % 2 == 0:
            season_type, season_id = ref.KHARIF, f"KHARIF_{year}"
        else:
            season_type, season_id = ref.RABI, f"RABI_{year}_{(year + 1) % 100:02d}"
        rows.append(
            {
                "season_index": i + 1,
                "season_id": season_id,
                "season_type": season_type,
                "agri_year": f"{year}-{(year + 1) % 100:02d}",
                "calendar_year": year,
                "is_history": i < N_SEASONS_TOTAL - 1,
            }
        )
    return pd.DataFrame(rows)


# ── generator ─────────────────────────────────────────────────────────────────


class SyntheticAgriDatasetGenerator:
    def __init__(self, config: SyntheticDatasetConfig | None = None) -> None:
        self.config = config or SyntheticDatasetConfig()
        streams = np.random.SeedSequence(self.config.seed).spawn(8)
        names = ("parcels", "irrigation", "weather", "crops", "ndvi", "market", "loans", "gaps")
        self.rng = {name: np.random.default_rng(s) for name, s in zip(names, streams, strict=True)}
        self.districts = ref.DISTRICTS
        self.seasons = build_seasons(self.config.history_start_year)

    # -- parcels ---------------------------------------------------------------

    def _generate_parcels(self) -> dict[str, np.ndarray]:
        cfg, rng = self.config, self.rng["parcels"]
        weights = np.array([d.weight for d in self.districts])
        counts = rng.multinomial(cfg.n_parcels, weights / weights.sum())

        cols: dict[str, list] = {k: [] for k in (
            "parcel_id", "district_idx", "village", "village_code", "latitude", "longitude",
            "farm_area_ha", "soil_type", "aspect", "rotation")}
        combos = [p + s for p in ref.VILLAGE_PREFIXES for s in ref.VILLAGE_SUFFIXES]

        for d_idx, (dist, count) in enumerate(zip(self.districts, counts, strict=True)):
            if count == 0:
                continue
            n_vill = max(3, int(round(count / cfg.parcels_per_village)))
            name_idx = rng.permutation(len(combos))[: min(n_vill, len(combos))]
            names = [combos[i] for i in name_idx]
            names += [f"{combos[i % len(combos)]}-{i // len(combos) + 1}" for i in range(len(names), n_vill)]
            cos_lat = np.cos(np.radians(dist.lat))
            ang = rng.uniform(0, 2 * np.pi, n_vill)
            rad = dist.radius_deg * np.sqrt(rng.random(n_vill))
            v_lat = dist.lat + rad * np.sin(ang)
            v_lon = dist.lon + rad * np.cos(ang) / cos_lat
            v_share = rng.dirichlet(np.full(n_vill, 3.0))
            v_idx = rng.choice(n_vill, size=count, p=v_share)

            jitter = np.clip(rng.normal(0, 0.012, (count, 2)), -0.03, 0.03)
            lat = v_lat[v_idx] + jitter[:, 0]
            lon = v_lon[v_idx] + jitter[:, 1] / cos_lat
            area = np.clip(np.exp(rng.normal(np.log(dist.median_farm_area_ha), 0.75, count)), 0.2, 25.0)
            soils = list(dist.soil_mix.keys())
            soil_p = np.array(list(dist.soil_mix.values()))
            soil = np.array(soils)[rng.choice(len(soils), size=count, p=soil_p / soil_p.sum())]

            cols["parcel_id"] += [f"SYN-{dist.state_code}-{dist.district_code}-{i + 1:06d}" for i in range(count)]
            cols["district_idx"] += [d_idx] * count
            cols["village"] += [names[i] for i in v_idx]
            cols["village_code"] += [f"{dist.district_code}-V{i + 1:03d}" for i in v_idx]
            cols["latitude"] += lat.round(6).tolist()
            cols["longitude"] += lon.round(6).tolist()
            cols["farm_area_ha"] += area.round(3).tolist()
            cols["soil_type"] += soil.tolist()
            cols["aspect"] += rng.uniform(1.0, 3.0, count).tolist()
            cols["rotation"] += rng.uniform(0.0, np.pi, count).tolist()

        out = {k: np.asarray(v) for k, v in cols.items()}
        n = len(out["parcel_id"])
        # Latent (never exported) farm-level factors.
        out["soil_quality"] = np.array([ref.SOIL_QUALITY_SHIFT[s] for s in out["soil_type"]]) + rng.normal(0, 0.6, n)
        out["management"] = rng.normal(0, 1, n)
        return out

    @staticmethod
    def _boundary_wkt(lat: np.ndarray, lon: np.ndarray, area_ha: np.ndarray,
                      aspect: np.ndarray, rotation: np.ndarray) -> list[str]:
        """Rotated rectangular parcel boundary as WKT POLYGON (EPSG:4326, lon lat order)."""
        area_m2 = area_ha * 10_000.0
        width = np.sqrt(area_m2 / aspect)
        length = width * aspect
        corners = np.array([[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, 0.5]])
        wkts: list[str] = []
        m_per_deg = 111_320.0
        for i in range(len(lat)):
            c, s = np.cos(rotation[i]), np.sin(rotation[i])
            x = corners[:, 0] * length[i]
            y = corners[:, 1] * width[i]
            xr, yr = x * c - y * s, x * s + y * c
            plat = lat[i] + yr / m_per_deg
            plon = lon[i] + xr / (m_per_deg * np.cos(np.radians(lat[i])))
            pts = [f"{plon[k]:.7f} {plat[k]:.7f}" for k in range(4)]
            pts.append(pts[0])
            wkts.append(f"POLYGON(({', '.join(pts)}))")
        return wkts

    # -- irrigation ------------------------------------------------------------

    def _generate_irrigation(self, p: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
        rng = self.rng["irrigation"]
        n = len(p["parcel_id"])
        d_idx = p["district_idx"]
        prob = np.array([self.districts[i].irrigation_prob for i in d_idx])
        prob = np.clip(prob + 0.05 * p["management"], 0.01, 0.995)
        available = rng.random(n) < prob

        mix = np.vstack([_weights_vector(d.irrigation_mix, ref.IRRIGATION_TYPES) for d in self.districts])[d_idx]
        type_idx = _categorical_draw(rng, mix)
        itype = np.where(available, np.array(ref.IRRIGATION_TYPES)[type_idx], ref.IRRIGATION_NONE)

        reliability = np.zeros(n)
        for t, (a, b) in ref.IRRIGATION_RELIABILITY_BETA.items():
            m = itype == t
            reliability[m] = rng.beta(a, b, m.sum())
        frac = np.where(available, np.clip(rng.beta(6.0, 1.5, n), 0.2, 1.0), 0.0)
        erosion = np.array([ref.IRRIGATION_DROUGHT_EROSION.get(t, 0.0) for t in itype])
        return {
            "irrigation_available": available,
            "irrigation_type": itype,
            "irrigation_reliability": reliability.round(4),
            "irrigated_area_fraction": frac.round(4),
            "buffer": reliability.round(4) * frac.round(4),
            "erosion": erosion,
        }

    # -- weather ---------------------------------------------------------------

    def _generate_weather(self, p: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
        rng = self.rng["weather"]
        n, S = len(p["parcel_id"]), N_SEASONS_TOTAL
        d_idx = p["district_idx"]
        states = sorted({d.state for d in self.districts})
        state_of = np.array([states.index(d.state) for d in self.districts])
        n_d = len(self.districts)

        z_state = rng.normal(0, 1, (len(states), S))
        z_dist = 0.6 * z_state[state_of] + 0.8 * rng.normal(0, 1, (n_d, S))  # (n_d, S), ~N(0,1)
        t_anom_dist = rng.normal(0, 0.7, (n_d, S))

        is_kharif = (self.seasons["season_type"].to_numpy() == ref.KHARIF)
        annual = np.array([d.annual_rainfall_mm for d in self.districts])
        kshare = np.array([d.kharif_rain_share for d in self.districts])
        cv_k = np.array([d.rain_cv for d in self.districts])
        normal_d = np.where(is_kharif[None, :], (annual * kshare)[:, None], (annual * (1 - kshare) * 0.7)[:, None])
        cv_d = np.where(is_kharif[None, :], cv_k[:, None], np.minimum(0.8, cv_k * 1.8)[:, None])
        factor_d = np.exp(cv_d * z_dist - cv_d**2 / 2)

        parcel_factor = np.exp(rng.normal(0, 0.07, (n, S)) - 0.07**2 / 2)
        normal = normal_d[d_idx]
        rainfall = normal * factor_d[d_idx] * parcel_factor
        rain_ratio = rainfall / normal

        dry = np.maximum(0.0, -z_dist)
        heat_coupling = np.where(is_kharif, 0.8, 0.3)[None, :]
        t_anom_d = t_anom_dist + heat_coupling * dry
        t_anom = t_anom_d[d_idx] + rng.normal(0, 0.25, (n, S))
        tmax_base = np.where(
            is_kharif[None, :],
            np.array([d.tmax_kharif_c for d in self.districts])[:, None],
            np.array([d.tmax_rabi_c for d in self.districts])[:, None],
        )[d_idx]
        tmax = tmax_base + t_anom
        diurnal = np.where(is_kharif[None, :], 9.0, 13.0) + rng.normal(0, 0.5, (n, S))
        tmin = tmax - diurnal
        thr = np.where(is_kharif, 35.0, 32.0)[None, :]
        heat_days = rng.poisson(120 * 0.5 * _sigmoid((tmax - thr) / 1.5))
        heat_days = np.minimum(heat_days, 120)

        # Regional (district) drought index: SPI-like rainfall standardisation + heat anomaly.
        spi_d = (np.log(factor_d) + cv_d**2 / 2) / cv_d  # == z_dist
        drought_idx_d = np.maximum(0.0, -spi_d) + 0.3 * np.maximum(0.0, t_anom_d)
        drought_idx = drought_idx_d[d_idx]
        drought_cls = np.digitize(drought_idx, [0.5, 1.0, 1.5, 2.0])

        deficit = np.clip(1.0 - rain_ratio, 0.0, 1.0)
        deficit_eff = deficit.copy()
        for s in range(1, S):  # Rabi depends partly on carried-over Kharif soil moisture/storage.
            if not is_kharif[s]:
                deficit_eff[:, s] = 0.4 * deficit[:, s] + 0.6 * deficit[:, s - 1]

        return {
            "normal": normal, "rainfall": rainfall, "rain_ratio": rain_ratio,
            "tmax": tmax, "tmin": tmin, "t_anom": t_anom, "heat_days": heat_days,
            "drought_idx": drought_idx, "drought_cls": drought_cls,
            "deficit_eff": deficit_eff, "z_dist": z_dist,
        }

    # -- crops & NDVI ----------------------------------------------------------

    def _crop_probabilities(self, season_type: str, irrigated: np.ndarray, reliability: np.ndarray,
                            deficit: np.ndarray, d_idx: np.ndarray, allow_fallow: bool) -> np.ndarray:
        cats = ref.ALL_CROP_CODES
        attr = "kharif_crops" if season_type == ref.KHARIF else "rabi_crops"
        base = np.vstack([_weights_vector(getattr(d, attr), cats) for d in self.districts])[d_idx]
        probs = base.copy()
        fallow_col = cats.index(ref.FALLOW)
        if season_type == ref.RABI:
            rainfed_ok = np.array([c in ref.CROPS and ref.CROPS[c].rabi_rainfed_ok for c in cats])
            rf = ~irrigated
            probs[rf] = probs[rf] * rainfed_ok[None, :]
            has_rainfed = probs[rf].sum(axis=1) > 0
            fallow_p = np.where(has_rainfed, 0.30, 0.85)
            probs[rf] = np.where(has_rainfed[:, None], probs[rf], 0.0)
            probs[rf, fallow_col] = 0.0
            probs[rf] = probs[rf] / np.where(probs[rf].sum(axis=1, keepdims=True) > 0,
                                             probs[rf].sum(axis=1, keepdims=True), 1)
            probs[rf] *= (1 - fallow_p)[:, None]
            probs[rf, fallow_col] = fallow_p
            low_rel = irrigated & (reliability < 0.3)
            probs[low_rel, fallow_col] += 0.05
        else:
            probs[:, fallow_col] += 0.02 + 0.15 * (deficit > 0.4)
        if not allow_fallow:
            probs[:, fallow_col] = 0.0
            empty = probs.sum(axis=1) == 0
            probs[empty] = base[empty]
            probs[empty, fallow_col] = 0.0
        return probs

    def _generate_crops(self, p: dict[str, np.ndarray], irr: dict[str, np.ndarray],
                        w: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
        rng = self.rng["crops"]
        n, S = len(p["parcel_id"]), N_SEASONS_TOTAL
        cats = np.array(ref.ALL_CROP_CODES)
        crop = np.empty((n, S), dtype=object)
        duration = np.zeros((n, S), dtype=int)
        nat = np.datetime64("NaT", "D")
        sow_dates = np.full((n, S), nat, dtype="datetime64[D]")
        harvest = np.full((n, S), nat, dtype="datetime64[D]")
        last_by_type: dict[str, np.ndarray] = {}
        for s in range(S):
            st = self.seasons.loc[s, "season_type"]
            year = int(self.seasons.loc[s, "calendar_year"])
            is_outcome = s == S - 1
            probs = self._crop_probabilities(st, irr["irrigation_available"], irr["irrigation_reliability"],
                                             w["deficit_eff"][:, s], p["district_idx"], allow_fallow=not is_outcome)
            chosen = cats[_categorical_draw(rng, probs)]
            if st in last_by_type:  # crop persistence: farmers often repeat last same-season crop
                prev = last_by_type[st]
                repeat = (rng.random(n) < 0.65) & (prev != ref.FALLOW)
                chosen = np.where(repeat, prev, chosen)

            m = rng.choice(ref.SOWING_MONTHS[st], size=n)
            day = rng.integers(1, 29, size=n)
            dates = np.array([np.datetime64(date(year, int(mm), int(dd))) for mm, dd in zip(m, day, strict=True)],
                             dtype="datetime64[D]")
            if s > 0:
                # A crop can only be sown after the previous season's harvest (+ 7-20 days field preparation).
                prev_h = harvest[:, s - 1]
                earliest = prev_h + rng.integers(7, 21, size=n).astype("timedelta64[D]")
                dates = np.where(~np.isnat(prev_h) & (earliest > dates), earliest, dates)
                if st == ref.RABI and not is_outcome:
                    # Long-duration Kharif crops harvested too late leave no window for a Rabi crop.
                    too_late = dates > np.datetime64(date(year, 12, 31))
                    chosen = np.where(too_late, ref.FALLOW, chosen)
                    dates = np.minimum(dates, np.datetime64(date(year, 12, 31)))
            for code, prof in ref.CROPS.items():
                mask = chosen == code
                duration[mask, s] = rng.integers(prof.duration_days[0], prof.duration_days[1] + 1, mask.sum())
            crop[:, s] = chosen
            fallow = chosen == ref.FALLOW
            sow_dates[:, s] = np.where(fallow, nat, dates)
            harvest[:, s] = np.where(fallow, nat, dates + duration[:, s].astype("timedelta64[D]"))
            last_by_type[st] = chosen
        return {"crop": crop, "duration": duration, "sowing_date": sow_dates}

    def _simulate_ndvi(self, p: dict[str, np.ndarray], irr: dict[str, np.ndarray],
                       w: dict[str, np.ndarray], crops: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
        cfg, rng = self.config, self.rng["ndvi"]
        n, H, K = len(p["parcel_id"]), N_SEASONS_TOTAL - 1, cfg.ndvi_obs_per_season
        crop = crops["crop"][:, :H]
        is_fallow = crop == ref.FALLOW
        peak_ref = np.vectorize(lambda c: ref.CROPS[c].peak_ndvi if c in ref.CROPS else ref.FALLOW_PEAK_NDVI)(crop)
        sens = np.vectorize(lambda c: ref.CROPS[c].drought_sensitivity if c in ref.CROPS else 0.0)(crop)
        width = np.vectorize(lambda c: ref.CROPS[c].canopy_width if c in ref.CROPS else 0.30)(crop)

        deficit = w["deficit_eff"][:, :H]
        buffer_eff = irr["buffer"][:, None] * (1 - irr["erosion"][:, None] * deficit)
        stress = sens * deficit * (1 - buffer_eff) * 0.75 + 0.02 * np.maximum(0.0, w["t_anom"][:, :H])
        vigour_true = np.clip(1 + 0.07 * p["soil_quality"][:, None] + 0.06 * p["management"][:, None]
                              - stress + rng.normal(0, 0.05, (n, H)), 0.30, 1.20)

        base = np.clip(0.16 + rng.normal(0, 0.03, (n, H)), 0.08, 0.25)
        peak = np.where(is_fallow, base + rng.uniform(0, 0.08, (n, H)), peak_ref * vigour_true)
        tpeak = 0.55 + rng.normal(0, 0.04, (n, H))
        t = np.linspace(0.05, 0.95, K)[None, None, :] + rng.uniform(-0.02, 0.02, (n, H, K))
        curve = np.exp(-(((t - tpeak[..., None]) / width[..., None]) ** 2))
        ndvi = base[..., None] + (peak - base)[..., None] * curve + rng.normal(0, 0.025, (n, H, K))
        ndvi = np.clip(ndvi, -0.1, 0.95)

        is_kharif = (self.seasons["season_type"].to_numpy()[:H] == ref.KHARIF)
        annual = np.array([d.annual_rainfall_mm for d in self.districts])[p["district_idx"]]
        kshare = np.array([d.kharif_rain_share for d in self.districts])[p["district_idx"]]
        share = np.where(is_kharif[None, :], kshare[:, None], (1 - kshare)[:, None])
        p_cloud = 0.05 + 0.35 * share * np.minimum(1.0, annual / 1200.0)[:, None]
        valid = rng.random((n, H, K)) >= p_cloud[..., None]
        valid_cnt = valid.sum(axis=2)

        masked = np.where(valid, ndvi, np.nan)
        ok = valid_cnt >= cfg.min_valid_ndvi_obs
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            mean = np.where(ok, np.nanmean(masked, axis=2), np.nan)
            mn = np.where(ok, np.nanmin(masked, axis=2), np.nan)
            mx = np.where(ok, np.nanmax(masked, axis=2), np.nan)
            sd = np.where(ok, np.nanstd(masked, axis=2), np.nan)
        vigour_obs = np.where(ok & ~is_fallow, mx / peak_ref, np.nan)
        return {
            "ndvi_mean": mean.round(4), "ndvi_min": mn.round(4), "ndvi_max": mx.round(4), "ndvi_std": sd.round(4),
            "valid_cnt": valid_cnt, "cloud_pct": ((1 - valid_cnt / K) * 100).round(1),
            "vigour": np.round(vigour_obs, 4), "is_fallow": is_fallow, "p_cloud": p_cloud,
        }

    # -- market ----------------------------------------------------------------

    def _generate_market(self, p: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
        rng = self.rng["market"]
        n = len(p["parcel_id"])
        d_idx = p["district_idx"]
        med = np.array([d.median_market_km for d in self.districts])[d_idx]
        dist = np.clip(np.exp(rng.normal(np.log(med), 0.55)), 0.5, 80.0)
        paved_share = np.array([d.paved_road_share for d in self.districts])[d_idx]
        p_paved = np.clip(paved_share - 0.004 * (dist - med), 0.10, 0.95)
        probs = np.column_stack([p_paved, (1 - p_paved) * 0.6, (1 - p_paved) * 0.4])
        road = np.array(ref.ROAD_TYPES)[_categorical_draw(rng, probs)]
        mean_gap = np.select([road == "PAVED_ALL_WEATHER", road == "GRAVEL"], [0.2, 1.5], 3.5)
        paved_km = np.clip(rng.exponential(mean_gap), 0.0, 25.0)
        score = np.array([ref.ROAD_TYPE_SCORE[r] for r in road])
        road_idx = score * np.exp(-paved_km / 8.0)
        market_idx = 0.6 * np.exp(-dist / 30.0) + 0.4 * road_idx
        n_markets = np.maximum(2, np.round(np.array([d.radius_deg for d in self.districts]) * 20).astype(int))
        mkt_no = rng.integers(0, n_markets[d_idx])
        mkt_id = np.array([f"{self.districts[d].district_code}-MKT{k + 1:02d}" for d, k in zip(d_idx, mkt_no,
                                                                                              strict=True)])
        return {
            "nearest_market_id": mkt_id, "distance_to_market_km": dist.round(2), "road_type": road,
            "distance_to_paved_road_km": paved_km.round(2), "road_access_index": road_idx.round(4),
            "market_access_index": market_idx.round(4),
        }

    # -- orchestration ---------------------------------------------------------

    def generate(self) -> SyntheticDataset:
        from app.datasets.synthetic.features import build_indicator_tables, build_model_features

        cfg = self.config
        p = self._generate_parcels()
        n, H = len(p["parcel_id"]), N_SEASONS_TOTAL - 1
        irr = self._generate_irrigation(p)
        w = self._generate_weather(p)
        crops = self._generate_crops(p, irr, w)
        nd = self._simulate_ndvi(p, irr, w, crops)
        mk = self._generate_market(p)
        districts = [self.districts[i] for i in p["district_idx"]]

        # Rain-gauge gaps in raw seasonal rainfall (documented missingness).
        gap = self.rng["gaps"].random((n, H)) < cfg.rainfall_gap_rate
        normal_hist = w["normal"][:, :H].round(1)
        rain_hist = np.where(gap, np.nan, w["rainfall"][:, :H].round(1))
        dev_hist = np.where(gap, np.nan, ((rain_hist / normal_hist - 1) * 100).round(2))

        # Seasonal water availability: irrigation buffer topped up by rainfall adequacy.
        is_kharif_h = (self.seasons["season_type"].to_numpy()[:H] == ref.KHARIF)
        buffer_eff = irr["buffer"][:, None] * (1 - irr["erosion"][:, None] * w["deficit_eff"][:, :H])
        rain_adequacy = np.clip(w["rain_ratio"][:, :H], 0, 1.2) / 1.2 * np.where(is_kharif_h, 1.0, 0.5)[None, :]
        water_avail = np.clip(buffer_eff + (1 - buffer_eff) * rain_adequacy, 0, 1)

        parcels = pd.DataFrame({
            "parcel_id": p["parcel_id"],
            "state": [d.state for d in districts],
            "state_code": [d.state_code for d in districts],
            "district": [d.district for d in districts],
            "district_code": [d.district_code for d in districts],
            "village": p["village"],
            "village_code": p["village_code"],
            "agro_climatic_zone": [d.agro_climatic_zone for d in districts],
            "latitude": p["latitude"],
            "longitude": p["longitude"],
            "farm_area_ha": p["farm_area_ha"],
            "soil_type": p["soil_type"],
            "boundary_wkt": self._boundary_wkt(p["latitude"], p["longitude"], p["farm_area_ha"],
                                               p["aspect"], p["rotation"]),
            "crs_epsg": 4326,
            "data_origin": "SYNTHETIC",
        })

        hist = self.seasons.iloc[:H]
        rep = lambda a: np.repeat(a, H)  # noqa: E731 - parcel-level -> parcel-season rows
        til = lambda col: np.tile(hist[col].to_numpy(), n)  # noqa: E731
        record_id = [f"{pid}-S{s}" for pid in p["parcel_id"] for s in range(1, H + 1)]
        crop_flat = crops["crop"][:, :H].reshape(-1)
        sow = crops["sowing_date"][:, :H].reshape(-1)
        dur = crops["duration"][:, :H].reshape(-1)
        harvest = sow + dur.astype("timedelta64[D]")

        vig = nd["vigour"].reshape(-1)
        vig_cls = np.where(np.isnan(vig), "NOT_APPLICABLE",
                           np.array(ref.VIGOUR_CLASSES)[np.digitize(np.nan_to_num(vig), [0.70, 0.85, 1.00])])
        vig_cls = np.where(crop_flat == ref.FALLOW, "NOT_APPLICABLE",
                           np.where(np.isnan(vig), "UNOBSERVED", vig_cls))

        crop_history = pd.DataFrame({
            "record_id": record_id,
            "parcel_id": rep(p["parcel_id"]),
            "season_index": til("season_index"),
            "season_id": til("season_id"),
            "sowing_season": til("season_type"),
            "agri_year": til("agri_year"),
            "crop_type": crop_flat,
            "is_fallow": crop_flat == ref.FALLOW,
            "sowing_date": pd.to_datetime(sow),
            "harvest_date": pd.to_datetime(harvest),
            "crop_duration_days": dur,
            "crop_vigour_index": vig,
            "vigour_class": vig_cls,
        })

        seasonal_ndvi = pd.DataFrame({
            "record_id": record_id,
            "parcel_id": rep(p["parcel_id"]),
            "season_index": til("season_index"),
            "season_id": til("season_id"),
            "ndvi_obs_scheduled": cfg.ndvi_obs_per_season,
            "ndvi_obs_valid": nd["valid_cnt"].reshape(-1),
            "cloud_masked_pct": nd["cloud_pct"].reshape(-1),
            "ndvi_mean": nd["ndvi_mean"].reshape(-1),
            "ndvi_min": nd["ndvi_min"].reshape(-1),
            "ndvi_max": nd["ndvi_max"].reshape(-1),
            "ndvi_std": nd["ndvi_std"].reshape(-1),
            "ndvi_quality_flag": np.where(nd["valid_cnt"].reshape(-1) >= cfg.min_valid_ndvi_obs,
                                          "OK", "INSUFFICIENT_CLEAR_OBS"),
            "source": "SYNTHETIC_SATELLITE_PROXY",
        })

        irrigation = pd.DataFrame({
            "parcel_id": p["parcel_id"],
            "irrigation_available": irr["irrigation_available"],
            "irrigation_type": irr["irrigation_type"],
            "irrigation_reliability": irr["irrigation_reliability"],
            "irrigated_area_fraction": irr["irrigated_area_fraction"],
            "water_availability_index": water_avail.mean(axis=1).round(4),
        })

        weather_seasonal = pd.DataFrame({
            "record_id": record_id,
            "parcel_id": rep(p["parcel_id"]),
            "season_index": til("season_index"),
            "season_id": til("season_id"),
            "rainfall_normal_mm": normal_hist.reshape(-1),
            "rainfall_mm": rain_hist.reshape(-1),
            "rainfall_deviation_pct": dev_hist.reshape(-1),
            "tmax_mean_c": w["tmax"][:, :H].reshape(-1).round(2),
            "tmin_mean_c": w["tmin"][:, :H].reshape(-1).round(2),
            "tmax_anomaly_c": w["t_anom"][:, :H].reshape(-1).round(2),
            "heat_stress_days": w["heat_days"][:, :H].reshape(-1),
            "drought_index": w["drought_idx"][:, :H].reshape(-1).round(4),
            "drought_severity_class": np.array(ref.DROUGHT_CLASSES)[w["drought_cls"][:, :H].reshape(-1)],
            "drought_severity_level": w["drought_cls"][:, :H].reshape(-1),
            "water_availability_index": water_avail.reshape(-1).round(4),
        })

        market = pd.DataFrame({"parcel_id": p["parcel_id"], **mk})

        raw = {
            "parcels": parcels, "crop_history": crop_history, "seasonal_ndvi": seasonal_ndvi,
            "irrigation": irrigation, "weather_seasonal": weather_seasonal, "market_access": market,
        }
        interim = build_indicator_tables(raw, cfg)

        outcomes, diag = self._generate_outcomes(p, irr, w, crops, raw, interim)
        raw["credit_outcomes"] = outcomes
        model_features, feature_cols = build_model_features(raw, interim)
        return SyntheticDataset(
            config=cfg, seasons=self.seasons, raw=raw, interim=interim,
            processed={"model_features": model_features}, feature_columns=feature_cols, diagnostics=diag,
        )

    # -- outcomes --------------------------------------------------------------

    def _generate_outcomes(self, p, irr, w, crops, raw, interim) -> tuple[pd.DataFrame, dict[str, np.ndarray]]:
        cfg, rng = self.config, self.rng["loans"]
        n = len(p["parcel_id"])
        agri = interim["agri_indicators"]
        wx = interim["weather_drought_indicators"]
        mk = raw["market_access"]
        out_season = self.seasons.iloc[-1]

        financed = crops["crop"][:, -1]
        sof = np.array([ref.CROPS[c].scale_of_finance_inr_ha for c in financed], dtype=float)
        ratio = np.clip(np.exp(rng.normal(np.log(0.85) - 0.05 * p["management"], 0.25)), 0.30, 1.80).round(3)
        amount = np.round(p["farm_area_ha"] * sof * ratio, -2)

        irrigated = irr["irrigation_available"].astype(float)
        c = TARGET_COEFFICIENTS
        drought_exp = wx["drought_exposure_seasons"].to_numpy()
        r_obs = (
            c["vigour_mean_5s"] * (agri["vigour_mean_5s"].to_numpy() - 0.90)
            + c["vigour_trend_slope"] * agri["vigour_trend_slope"].to_numpy()
            + c["vigour_std_5s"] * (agri["vigour_std_5s"].to_numpy() - 0.08)
            + c["no_irrigation"] * (1 - irrigated)
            + c["water_availability_index"] * (raw["irrigation"]["water_availability_index"].to_numpy() - 0.6)
            + c["drought_exposure_seasons"] * drought_exp
            + c["rainfall_dev_std_pct"] * (wx["rainfall_dev_std_pct"].to_numpy() - 20)
            + c["log_market_distance"] * np.log(mk["distance_to_market_km"].to_numpy() / 10)
            + c["road_access_index"] * (mk["road_access_index"].to_numpy() - 0.6)
            + c["loan_to_sof_ratio"] * (ratio - 0.85)
            + c["over_leverage_kink"] * np.maximum(0.0, ratio - 1.15)
            + c["monocrop"] * (agri["crop_diversity_count"].to_numpy() <= 1)
            + c["fallow_seasons"] * agri["fallow_seasons"].to_numpy()
            + c["drought_x_rainfed"] * ((drought_exp >= 2) & (irrigated == 0))
        )
        latent = LATENT_COEFFICIENTS["management"] * p["management"] + LATENT_COEFFICIENTS["soil_quality"] * (
            p["soil_quality"] - p["soil_quality"].mean())
        # Outcome-season regional drought shock (drier => positive). Never exported.
        shock_z = -w["z_dist"][p["district_idx"], -1]
        shock = OUTCOME_SHOCK_COEFFICIENT * shock_z * (1 - 0.7 * irr["buffer"])
        logit_wo_bias = r_obs + latent + shock

        lo, hi = -10.0, 10.0
        for _ in range(80):  # bisection: mean probability == target prevalence
            mid = (lo + hi) / 2
            if _sigmoid(mid + logit_wo_bias).mean() > cfg.target_prevalence:
                hi = mid
            else:
                lo = mid
        bias = (lo + hi) / 2
        prob = _sigmoid(bias + logit_wo_bias)
        target = (rng.random(n) < prob).astype(np.int8)

        restructured = (target == 1) & (rng.random(n) < RESTRUCTURE_SHARE_OF_HIGH_RISK)
        dpd = np.where(
            target == 1,
            np.where(restructured, rng.integers(30, 181, n), rng.integers(90, 366, n)),
            np.where(rng.random(n) < 0.7, 0, rng.integers(1, 90, n)),
        )
        loans = pd.DataFrame({
            "loan_id": [f"SYN-LN-{i + 1:07d}" for i in range(n)],
            "parcel_id": p["parcel_id"],
            "loan_product": "KCC_CROP_LOAN_SYNTHETIC",
            "sanction_season_id": out_season["season_id"],
            "financed_crop": financed,
            "scale_of_finance_inr_ha": sof.astype(int),
            "loan_amount_inr": amount.astype(np.int64),
            "loan_to_sof_ratio": ratio,
            "tenure_months": 12,
            "observation_window_months": 12,
            "max_days_past_due": dpd.astype(int),
            "restructured_flag": restructured,
            "target_high_risk": target,
            "label_definition_version": "v1",
        })
        diag = {"observable_logit": r_obs, "probability": prob, "bias": np.array([bias]),
                "latent_logit": latent, "outcome_shock_logit": shock}
        return loans, diag


def generate_dataset(config: SyntheticDatasetConfig | None = None) -> SyntheticDataset:
    """Generate the full synthetic dataset in memory."""
    return SyntheticAgriDatasetGenerator(config).generate()
