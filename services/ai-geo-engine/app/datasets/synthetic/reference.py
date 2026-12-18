"""Static agronomic reference tables used to parameterise the synthetic generator.

District centroids are approximate public geographic coordinates of real Indian
agricultural districts. Every *parcel*, *village*, measurement and outcome
generated from these tables is synthetic. Agro-climatic parameters are rounded,
indicative values chosen for plausibility; they are not official statistics.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# ── Crops ─────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class CropProfile:
    code: str
    name: str
    duration_days: tuple[int, int]
    # Typical peak-season NDVI of a healthy canopy.
    peak_ndvi: float
    # 0 (tolerant) .. 1 (highly sensitive) response to seasonal water deficit.
    drought_sensitivity: float
    # Width of the NDVI phenology curve on a 0..1 season-progress axis.
    canopy_width: float
    # Can be grown without irrigation in the Rabi (post-monsoon) season.
    rabi_rainfed_ok: bool
    # Indicative scale of finance (INR per hectare) used to size synthetic loans.
    scale_of_finance_inr_ha: int


CROPS: dict[str, CropProfile] = {
    c.code: c
    for c in (
        CropProfile("RICE", "Rice (paddy)", (110, 150), 0.80, 0.90, 0.30, False, 62_000),
        CropProfile("WHEAT", "Wheat", (110, 140), 0.78, 0.55, 0.28, False, 55_000),
        CropProfile("COTTON", "Cotton", (150, 180), 0.70, 0.60, 0.34, False, 70_000),
        CropProfile("SOYBEAN", "Soybean", (90, 110), 0.76, 0.70, 0.26, False, 45_000),
        CropProfile("MAIZE", "Maize", (90, 120), 0.75, 0.70, 0.27, False, 48_000),
        CropProfile("GROUNDNUT", "Groundnut", (100, 130), 0.66, 0.60, 0.28, False, 52_000),
        CropProfile("PIGEON_PEA", "Pigeon pea (tur)", (150, 180), 0.64, 0.40, 0.33, False, 40_000),
        CropProfile("PEARL_MILLET", "Pearl millet (bajra)", (70, 90), 0.58, 0.30, 0.24, False, 28_000),
        CropProfile("SORGHUM", "Sorghum (jowar)", (100, 120), 0.60, 0.35, 0.26, True, 30_000),
        CropProfile("MUSTARD", "Rapeseed & mustard", (100, 130), 0.68, 0.40, 0.27, True, 38_000),
        CropProfile("CHICKPEA", "Chickpea (gram)", (90, 120), 0.60, 0.35, 0.26, True, 40_000),
    )
}

FALLOW = "FALLOW"
FALLOW_PEAK_NDVI = 0.22
ALL_CROP_CODES: tuple[str, ...] = (*CROPS.keys(), FALLOW)

# ── Irrigation ────────────────────────────────────────────────────────────────

IRRIGATION_TYPES: tuple[str, ...] = ("CANAL", "TUBEWELL", "OPEN_WELL", "DRIP_SPRINKLER", "TANK")
IRRIGATION_NONE = "NONE"
ALL_IRRIGATION_TYPES: tuple[str, ...] = (*IRRIGATION_TYPES, IRRIGATION_NONE)

# Beta(a, b) distribution of reliability (share of crop water demand reliably met).
IRRIGATION_RELIABILITY_BETA: dict[str, tuple[float, float]] = {
    "CANAL": (6.0, 3.5),  # mean ~0.63, tail-end shortages
    "TUBEWELL": (8.0, 2.0),  # mean ~0.80, power/groundwater constraints
    "OPEN_WELL": (4.0, 4.0),  # mean ~0.50, dries in deficit years
    "DRIP_SPRINKLER": (9.0, 1.8),  # mean ~0.83
    "TANK": (3.5, 4.5),  # mean ~0.44, monsoon-fed storage
}
# How strongly a seasonal rainfall deficit erodes the irrigation source (0..1).
IRRIGATION_DROUGHT_EROSION: dict[str, float] = {
    "CANAL": 0.45,
    "TUBEWELL": 0.15,
    "OPEN_WELL": 0.55,
    "DRIP_SPRINKLER": 0.20,
    "TANK": 0.70,
}

SOIL_TYPES: tuple[str, ...] = ("ALLUVIAL", "BLACK_COTTON", "RED_LATERITE", "ARID_SANDY")
# Mean of the latent soil-quality effect per soil type (standardised units).
SOIL_QUALITY_SHIFT: dict[str, float] = {
    "ALLUVIAL": 0.30,
    "BLACK_COTTON": 0.15,
    "RED_LATERITE": -0.20,
    "ARID_SANDY": -0.45,
}

ROAD_TYPES: tuple[str, ...] = ("PAVED_ALL_WEATHER", "GRAVEL", "KUCHCHA")
ROAD_TYPE_SCORE: dict[str, float] = {"PAVED_ALL_WEATHER": 1.0, "GRAVEL": 0.65, "KUCHCHA": 0.35}

DROUGHT_CLASSES: tuple[str, ...] = ("NONE", "MILD", "MODERATE", "SEVERE", "EXTREME")
VIGOUR_CLASSES: tuple[str, ...] = ("POOR", "FAIR", "GOOD", "EXCELLENT")

# Synthetic village name parts (generic toponym components; any match with a
# real settlement is coincidental). Each village also gets a unique code.
VILLAGE_PREFIXES: tuple[str, ...] = (
    "Ram", "Shiv", "Hari", "Sundar", "Chand", "Gopal", "Dev", "Nand", "Kamal", "Moti",
    "Basant", "Dhan", "Sona", "Hira", "Amar", "Jai", "Kesar", "Malik", "Nava", "Panch",
)
VILLAGE_SUFFIXES: tuple[str, ...] = (
    "pur", "garh", "nagar", "wadi", "khera", "palli", "gaon", "pura", "halli", "kheda",
)

# ── Seasons ───────────────────────────────────────────────────────────────────

KHARIF = "KHARIF"
RABI = "RABI"
# Sowing window (month numbers) per season type.
SOWING_MONTHS: dict[str, tuple[int, ...]] = {KHARIF: (6, 7), RABI: (10, 11, 12)}

# ── Districts ─────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class DistrictProfile:
    state: str
    state_code: str
    district: str
    district_code: str
    agro_climatic_zone: str
    lat: float
    lon: float
    # Spatial spread of synthetic villages around the centroid (degrees).
    radius_deg: float
    # Relative sampling weight of parcels in this district.
    weight: float
    annual_rainfall_mm: float
    # Share of annual rainfall falling in the Kharif window (remainder ~Rabi).
    kharif_rain_share: float
    # Inter-annual coefficient of variation of seasonal rainfall.
    rain_cv: float
    irrigation_prob: float
    irrigation_mix: dict[str, float]
    soil_mix: dict[str, float]
    median_farm_area_ha: float
    kharif_crops: dict[str, float]
    rabi_crops: dict[str, float]
    tmax_kharif_c: float
    tmax_rabi_c: float
    median_market_km: float
    paved_road_share: float = 0.55
    extra: dict[str, float] = field(default_factory=dict)


DISTRICTS: tuple[DistrictProfile, ...] = (
    DistrictProfile("Punjab", "PB", "Ludhiana", "LDH", "Trans-Gangetic Plains", 30.90, 75.85, 0.30, 1.0,
                    700, 0.78, 0.22, 0.98, {"TUBEWELL": 0.70, "CANAL": 0.28, "DRIP_SPRINKLER": 0.02},
                    {"ALLUVIAL": 0.95, "ARID_SANDY": 0.05}, 3.0,
                    {"RICE": 0.75, "MAIZE": 0.10, "COTTON": 0.15}, {"WHEAT": 0.92, "MUSTARD": 0.08},
                    34.0, 23.0, 8.0, 0.80),
    DistrictProfile("Punjab", "PB", "Bathinda", "BTI", "Trans-Gangetic Plains", 30.21, 74.95, 0.30, 0.8,
                    450, 0.80, 0.30, 0.95, {"CANAL": 0.50, "TUBEWELL": 0.45, "DRIP_SPRINKLER": 0.05},
                    {"ALLUVIAL": 0.60, "ARID_SANDY": 0.40}, 3.2,
                    {"COTTON": 0.55, "RICE": 0.35, "PEARL_MILLET": 0.10}, {"WHEAT": 0.85, "MUSTARD": 0.15},
                    36.0, 24.0, 10.0, 0.75),
    DistrictProfile("Haryana", "HR", "Karnal", "KNL", "Trans-Gangetic Plains", 29.69, 76.99, 0.25, 0.9,
                    750, 0.80, 0.24, 0.95, {"TUBEWELL": 0.75, "CANAL": 0.25},
                    {"ALLUVIAL": 1.0}, 2.2,
                    {"RICE": 0.80, "MAIZE": 0.10, "PEARL_MILLET": 0.10}, {"WHEAT": 0.90, "MUSTARD": 0.10},
                    34.0, 23.5, 7.0, 0.78),
    DistrictProfile("Haryana", "HR", "Hisar", "HSR", "Trans-Gangetic Plains", 29.15, 75.72, 0.30, 0.8,
                    450, 0.82, 0.32, 0.80, {"CANAL": 0.55, "TUBEWELL": 0.40, "DRIP_SPRINKLER": 0.05},
                    {"ALLUVIAL": 0.55, "ARID_SANDY": 0.45}, 2.5,
                    {"COTTON": 0.45, "PEARL_MILLET": 0.45, "RICE": 0.10},
                    {"WHEAT": 0.55, "MUSTARD": 0.35, "CHICKPEA": 0.10},
                    37.0, 24.0, 12.0, 0.65),
    DistrictProfile("Uttar Pradesh", "UP", "Meerut", "MRT", "Upper Gangetic Plains", 28.98, 77.71, 0.25, 0.8,
                    850, 0.82, 0.24, 0.92, {"TUBEWELL": 0.80, "CANAL": 0.20},
                    {"ALLUVIAL": 1.0}, 1.0,
                    {"RICE": 0.50, "MAIZE": 0.30, "PIGEON_PEA": 0.20}, {"WHEAT": 0.85, "MUSTARD": 0.15},
                    34.0, 24.0, 7.0, 0.70),
    DistrictProfile("Uttar Pradesh", "UP", "Bareilly", "BRY", "Upper Gangetic Plains", 28.37, 79.43, 0.30, 1.0,
                    1050, 0.85, 0.24, 0.85, {"TUBEWELL": 0.85, "CANAL": 0.15},
                    {"ALLUVIAL": 1.0}, 0.8,
                    {"RICE": 0.70, "MAIZE": 0.20, "PIGEON_PEA": 0.10},
                    {"WHEAT": 0.80, "MUSTARD": 0.10, "CHICKPEA": 0.10},
                    33.5, 24.0, 9.0, 0.55),
    DistrictProfile("Bihar", "BR", "Purnia", "PRN", "Middle Gangetic Plains", 25.78, 87.47, 0.30, 0.9,
                    1500, 0.85, 0.22, 0.60, {"TUBEWELL": 0.70, "OPEN_WELL": 0.20, "TANK": 0.10},
                    {"ALLUVIAL": 1.0}, 0.6,
                    {"RICE": 0.80, "MAIZE": 0.20}, {"WHEAT": 0.45, "MAIZE": 0.35, "MUSTARD": 0.20},
                    33.0, 25.0, 9.0, 0.40),
    DistrictProfile("West Bengal", "WB", "Purba Bardhaman", "PBD", "Lower Gangetic Plains", 23.23, 87.86, 0.25, 0.9,
                    1400, 0.82, 0.20, 0.75, {"CANAL": 0.50, "TUBEWELL": 0.35, "TANK": 0.15},
                    {"ALLUVIAL": 0.85, "RED_LATERITE": 0.15}, 0.7,
                    {"RICE": 0.92, "MAIZE": 0.08}, {"MUSTARD": 0.55, "WHEAT": 0.25, "CHICKPEA": 0.20},
                    33.0, 26.0, 8.0, 0.55),
    DistrictProfile("Madhya Pradesh", "MP", "Indore", "IDR", "Malwa Plateau", 22.72, 75.86, 0.30, 0.9,
                    950, 0.92, 0.26, 0.55, {"TUBEWELL": 0.50, "OPEN_WELL": 0.40, "DRIP_SPRINKLER": 0.10},
                    {"BLACK_COTTON": 0.90, "RED_LATERITE": 0.10}, 2.0,
                    {"SOYBEAN": 0.70, "MAIZE": 0.20, "COTTON": 0.10}, {"WHEAT": 0.60, "CHICKPEA": 0.40},
                    32.0, 27.0, 10.0, 0.60),
    DistrictProfile("Madhya Pradesh", "MP", "Vidisha", "VDS", "Central Narmada Valley", 23.52, 77.81, 0.30, 0.8,
                    1100, 0.92, 0.27, 0.45, {"TUBEWELL": 0.55, "OPEN_WELL": 0.35, "CANAL": 0.10},
                    {"BLACK_COTTON": 0.85, "ALLUVIAL": 0.15}, 2.4,
                    {"SOYBEAN": 0.75, "RICE": 0.10, "PIGEON_PEA": 0.15}, {"WHEAT": 0.50, "CHICKPEA": 0.50},
                    32.5, 27.0, 13.0, 0.50),
    DistrictProfile("Maharashtra", "MH", "Yavatmal", "YTL", "Vidarbha Plateau", 20.39, 78.12, 0.35, 1.0,
                    950, 0.90, 0.30, 0.18, {"OPEN_WELL": 0.70, "DRIP_SPRINKLER": 0.30},
                    {"BLACK_COTTON": 0.90, "RED_LATERITE": 0.10}, 1.6,
                    {"COTTON": 0.55, "SOYBEAN": 0.30, "PIGEON_PEA": 0.15},
                    {"CHICKPEA": 0.50, "WHEAT": 0.20, "SORGHUM": 0.30},
                    34.0, 30.0, 15.0, 0.40),
    DistrictProfile("Maharashtra", "MH", "Ahmednagar", "ANR", "Western Maharashtra Plateau", 19.09, 74.74, 0.40, 0.9,
                    550, 0.80, 0.34, 0.40, {"OPEN_WELL": 0.50, "DRIP_SPRINKLER": 0.30, "CANAL": 0.20},
                    {"BLACK_COTTON": 0.70, "RED_LATERITE": 0.30}, 1.4,
                    {"PEARL_MILLET": 0.40, "SOYBEAN": 0.25, "PIGEON_PEA": 0.15, "COTTON": 0.20},
                    {"SORGHUM": 0.55, "CHICKPEA": 0.30, "WHEAT": 0.15},
                    33.0, 30.0, 14.0, 0.50),
    DistrictProfile("Gujarat", "GJ", "Rajkot", "RJT", "Saurashtra Peninsula", 22.30, 70.80, 0.35, 0.9,
                    650, 0.95, 0.40, 0.50, {"OPEN_WELL": 0.50, "DRIP_SPRINKLER": 0.35, "TUBEWELL": 0.15},
                    {"BLACK_COTTON": 0.75, "ARID_SANDY": 0.25}, 2.3,
                    {"GROUNDNUT": 0.55, "COTTON": 0.45}, {"WHEAT": 0.50, "CHICKPEA": 0.30, "MUSTARD": 0.20},
                    35.0, 31.0, 11.0, 0.65),
    DistrictProfile("Gujarat", "GJ", "Mehsana", "MSN", "North Gujarat Plains", 23.60, 72.38, 0.25, 0.7,
                    700, 0.95, 0.36, 0.80, {"TUBEWELL": 0.70, "DRIP_SPRINKLER": 0.20, "CANAL": 0.10},
                    {"ALLUVIAL": 0.60, "ARID_SANDY": 0.40}, 1.6,
                    {"COTTON": 0.40, "PEARL_MILLET": 0.30, "GROUNDNUT": 0.30}, {"WHEAT": 0.50, "MUSTARD": 0.50},
                    36.0, 30.0, 9.0, 0.70),
    DistrictProfile("Rajasthan", "RJ", "Sri Ganganagar", "SGN", "Northern Arid Irrigated Plains", 29.90, 73.88, 0.35, 0.7,
                    300, 0.80, 0.42, 0.85, {"CANAL": 0.85, "TUBEWELL": 0.15},
                    {"ARID_SANDY": 0.70, "ALLUVIAL": 0.30}, 4.0,
                    {"COTTON": 0.60, "PEARL_MILLET": 0.20, "GROUNDNUT": 0.20},
                    {"WHEAT": 0.50, "MUSTARD": 0.40, "CHICKPEA": 0.10},
                    38.0, 24.0, 14.0, 0.60),
    DistrictProfile("Karnataka", "KA", "Raichur", "RCR", "Northern Dry Zone", 16.20, 77.36, 0.30, 0.8,
                    650, 0.75, 0.32, 0.45, {"CANAL": 0.80, "TUBEWELL": 0.20},
                    {"BLACK_COTTON": 0.60, "RED_LATERITE": 0.40}, 1.8,
                    {"RICE": 0.40, "COTTON": 0.30, "PIGEON_PEA": 0.20, "GROUNDNUT": 0.10},
                    {"SORGHUM": 0.50, "CHICKPEA": 0.50},
                    33.0, 31.0, 13.0, 0.50),
    DistrictProfile("Karnataka", "KA", "Belagavi", "BGM", "Northern Transition Zone", 15.85, 74.50, 0.35, 0.8,
                    800, 0.80, 0.28, 0.45, {"TUBEWELL": 0.40, "CANAL": 0.35, "OPEN_WELL": 0.25},
                    {"BLACK_COTTON": 0.55, "RED_LATERITE": 0.45}, 1.3,
                    {"SOYBEAN": 0.35, "MAIZE": 0.35, "GROUNDNUT": 0.15, "RICE": 0.15},
                    {"SORGHUM": 0.40, "CHICKPEA": 0.35, "WHEAT": 0.25},
                    31.0, 30.0, 12.0, 0.55),
    DistrictProfile("Andhra Pradesh", "AP", "Guntur", "GNT", "Krishna-Godavari Delta", 16.31, 80.44, 0.30, 0.9,
                    900, 0.65, 0.26, 0.65, {"CANAL": 0.80, "TUBEWELL": 0.20},
                    {"BLACK_COTTON": 0.60, "ALLUVIAL": 0.40}, 1.2,
                    {"COTTON": 0.45, "RICE": 0.45, "MAIZE": 0.10}, {"CHICKPEA": 0.50, "MAIZE": 0.50},
                    34.0, 32.0, 9.0, 0.65),
    DistrictProfile("Andhra Pradesh", "AP", "Anantapur", "ATP", "Southern Dry Zone", 14.68, 77.60, 0.40, 0.8,
                    550, 0.70, 0.38, 0.20, {"TUBEWELL": 0.60, "DRIP_SPRINKLER": 0.40},
                    {"RED_LATERITE": 0.80, "BLACK_COTTON": 0.20}, 2.0,
                    {"GROUNDNUT": 0.80, "PIGEON_PEA": 0.20}, {"CHICKPEA": 0.60, "SORGHUM": 0.40},
                    34.0, 31.0, 16.0, 0.40),
    DistrictProfile("Telangana", "TG", "Warangal", "WGL", "Central Telangana Zone", 17.97, 79.59, 0.30, 0.8,
                    950, 0.80, 0.28, 0.55, {"TUBEWELL": 0.50, "TANK": 0.30, "CANAL": 0.20},
                    {"RED_LATERITE": 0.60, "BLACK_COTTON": 0.40}, 1.1,
                    {"COTTON": 0.45, "RICE": 0.45, "MAIZE": 0.10}, {"MAIZE": 0.50, "RICE": 0.30, "CHICKPEA": 0.20},
                    34.0, 31.0, 11.0, 0.55),
    DistrictProfile("Tamil Nadu", "TN", "Thanjavur", "TNJ", "Cauvery Delta", 10.79, 79.14, 0.25, 0.8,
                    1100, 0.35, 0.26, 0.85, {"CANAL": 0.70, "TUBEWELL": 0.30},
                    {"ALLUVIAL": 0.90, "RED_LATERITE": 0.10}, 0.9,
                    {"RICE": 0.90, "GROUNDNUT": 0.10}, {"RICE": 0.85, "CHICKPEA": 0.15},
                    35.0, 30.0, 7.0, 0.75),
)

# Approximate geographic bounding box of mainland India (validation guard).
INDIA_LAT_RANGE: tuple[float, float] = (6.5, 37.5)
INDIA_LON_RANGE: tuple[float, float] = (68.0, 97.5)
