"""Controlled mapping from SHAP contributions to loan-officer reason codes.

A reason code is emitted only when BOTH hold:

1. the feature's SHAP contribution has the matching sign and at least ``min_abs_contribution``
   magnitude (log-odds), and
2. the feature value supports the wording: for numeric features, the value lies strictly on
   the risk side of the training-district median for a risk-increasing reason, or strictly on
   the protective side for a protective reason (or exactly at the most favourable value seen in
   training, which uses the absolute ``best_text``, e.g. "No fallow seasons in the history").
   For categorical features the category must be declared risk / protective / either, and the
   contribution sign must agree with that declaration.

Wording describes *association with the model's estimate*, not causation.
"""

from __future__ import annotations

from dataclasses import dataclass

HIGH = "high"  # higher values are associated with higher estimated risk
LOW = "low"  # lower values are associated with higher estimated risk


@dataclass(frozen=True)
class NumericReason:
    code: str
    risk_when: str
    label: str
    risk_text: str
    protective_text: str
    best_text: str | None = None


@dataclass(frozen=True)
class CategoricalReason:
    code: str
    label: str
    # category -> "risk" | "protective" | "either"
    directions: dict[str, str]


R = NumericReason
# Texts are comparative ("than typical" = than the median training-district parcel) because support is
# judged against the training median. ``best_text`` is used only when the value sits at the most
# favourable extreme observed in training (e.g. zero fallow seasons).
NUMERIC_REASONS: dict[str, NumericReason] = {r.code.split(":")[1]: r for r in (
    R("DRT01:drought_exposure_seasons", HIGH, "Drought exposure", "High drought exposure (more drought seasons "
      "than typical)", "Lower drought exposure than typical", "No drought-exposure seasons in the history"),
    R("DRT02:severe_drought_seasons", HIGH, "Severe drought seasons", "More severe drought seasons than typical",
      "Fewer severe drought seasons than typical", "No severe drought seasons in the history"),
    R("DRT03:drought_index_mean", HIGH, "Average drought severity", "Higher average drought severity than typical",
      "Lower average drought severity than typical"),
    R("DRT04:drought_index_max", HIGH, "Worst drought severity", "More severe worst-season drought than typical",
      "Milder worst-season drought than typical"),
    R("RAI01:rainfall_dev_std_pct", HIGH, "Rainfall variability", "High rainfall variability (above typical)",
      "More stable seasonal rainfall than typical"),
    R("RAI02:rainfall_dev_mean_pct", LOW, "Average rainfall deviation", "Lower average rainfall than typical",
      "Higher average rainfall than typical"),
    R("RAI03:rainfall_dev_min_pct", LOW, "Worst rainfall deficit", "Deeper worst-season rainfall deficit than typical",
      "Shallower worst-season rainfall deficit than typical"),
    R("TMP01:tmax_mean_c", HIGH, "Seasonal temperature", "Higher seasonal temperatures than typical",
      "Lower seasonal temperatures than typical"),
    R("TMP02:tmax_anomaly_std_c", HIGH, "Temperature variability", "More variable seasonal temperatures than typical",
      "More stable seasonal temperatures than typical"),
    R("TMP03:heat_stress_days_mean", HIGH, "Heat-stress days", "More heat-stress days than typical",
      "Fewer heat-stress days than typical"),
    R("IRR01:irrigation_available", LOW, "Irrigation availability", "No assured irrigation source",
      "Assured irrigation source available", "Assured irrigation source available"),
    R("IRR02:irrigation_reliability", LOW, "Irrigation reliability", "Limited irrigation reliability (below typical)",
      "More reliable irrigation than typical"),
    R("IRR03:irrigated_area_fraction", LOW, "Irrigated share of parcel", "Smaller irrigable share of the parcel "
      "than typical", "Larger irrigable share of the parcel than typical", "Entire parcel irrigable"),
    R("IRR04:water_availability_index", LOW, "Water availability", "Lower seasonal water availability than typical",
      "Higher seasonal water availability than typical"),
    R("MKT01:distance_to_market_km", HIGH, "Market distance", "Farther from an agricultural market than typical",
      "Closer to an agricultural market than typical"),
    R("MKT02:distance_to_paved_road_km", HIGH, "Paved-road distance", "Farther from an all-weather road than typical",
      "Closer to an all-weather road than typical"),
    R("MKT03:road_access_index", LOW, "Road accessibility", "Poorer road accessibility than typical",
      "Better road accessibility than typical"),
    R("MKT04:market_access_index", LOW, "Market accessibility", "Poor market accessibility (below typical)",
      "Better market accessibility than typical"),
    R("VEG01:ndvi_mean_5s", LOW, "Average vegetation index", "Lower average vegetation index than typical "
      "(synthetic NDVI)", "Higher average vegetation index than typical (synthetic NDVI)"),
    R("VEG02:ndvi_min_5s", LOW, "Minimum vegetation index", "Lower minimum vegetation index than typical",
      "Higher minimum vegetation index than typical"),
    R("VEG03:ndvi_max_5s", LOW, "Peak vegetation index", "Weaker peak vegetation index than typical",
      "Stronger peak vegetation index than typical"),
    R("VEG04:ndvi_seasonal_std_5s", HIGH, "Vegetation consistency", "Vegetation index varies more across seasons "
      "than typical", "More consistent vegetation index across seasons than typical"),
    R("VEG05:ndvi_intra_season_std_mean", LOW, "In-season canopy development", "Weaker in-season canopy development "
      "than typical", "Stronger in-season canopy development than typical"),
    R("VEG06:ndvi_trend_slope", LOW, "Vegetation trend", "Weaker vegetation trend than typical",
      "Stronger vegetation trend than typical"),
    R("CRP01:vigour_mean_5s", LOW, "Crop vigour", "Lower crop vigour than typical", "Higher crop vigour than typical"),
    R("CRP02:vigour_min_5s", LOW, "Worst-season crop vigour", "Weaker worst-season crop vigour than typical",
      "Stronger worst-season crop vigour than typical"),
    R("CRP03:vigour_std_5s", HIGH, "Crop vigour stability", "Unstable crop vigour (more variable than typical)",
      "More stable crop vigour than typical"),
    R("CRP04:vigour_trend_slope", LOW, "Crop vigour trend", "Weaker crop vigour trend than typical",
      "Stronger crop vigour trend than typical"),
    R("CRP05:poor_vigour_seasons", HIGH, "Poor-vigour seasons", "More poor-vigour seasons than typical",
      "Fewer poor-vigour seasons than typical", "No poor-vigour seasons in the history"),
    R("CRP06:cropped_seasons", LOW, "Cropped seasons", "Fewer cropped seasons than typical",
      "More cropped seasons than typical", "Cropped in every history season"),
    R("CRP07:fallow_seasons", HIGH, "Fallow seasons", "More fallow seasons than typical",
      "Fewer fallow seasons than typical", "No fallow seasons in the history"),
    R("CRP08:crop_diversity_count", LOW, "Crop diversification", "Less crop diversification than typical",
      "More crop diversification than typical"),
    R("LON01:loan_to_sof_ratio", HIGH, "Loan vs scale of finance", "Proposed loan higher relative to scale of "
      "finance than typical", "Proposed loan lower relative to scale of finance than typical"),
    R("LON02:loan_amount_per_ha", HIGH, "Loan per hectare", "Higher proposed loan per hectare than typical",
      "Lower proposed loan per hectare than typical"),
)}

CATEGORICAL_REASONS: dict[str, CategoricalReason] = {
    "irrigation_type": CategoricalReason("IRR05", "Irrigation source", {
        "NONE": "risk", "CANAL": "protective", "TUBEWELL": "protective", "DRIP_SPRINKLER": "protective",
        "OPEN_WELL": "either", "TANK": "either"}),
    "road_type": CategoricalReason("MKT05", "Road type", {
        "KUCHCHA": "risk", "GRAVEL": "either", "PAVED_ALL_WEATHER": "protective"}),
    "soil_type": CategoricalReason("SOI01", "Soil type", {
        "ALLUVIAL": "either", "BLACK_COTTON": "either", "RED_LATERITE": "either", "ARID_SANDY": "either"}),
    "primary_crop": CategoricalReason("CRP09", "Primary crop pattern", {
        c: "either" for c in ("RICE", "WHEAT", "COTTON", "SOYBEAN", "MAIZE", "GROUNDNUT", "PIGEON_PEA",
                              "PEARL_MILLET", "SORGHUM", "MUSTARD", "CHICKPEA", "FALLOW")}),
}

DISPLAY_NAMES: dict[str, str] = {
    **{f: r.label for f, r in NUMERIC_REASONS.items()},
    **{f: r.label for f, r in CATEGORICAL_REASONS.items()},
}


def _pretty(category: str) -> str:
    return category.replace("_", " ").title()


def reason_for(feature: str, value: float | str, contribution: float, reference: dict[str, dict],
               min_abs_contribution: float) -> dict | None:
    """Return a reason code dict if the contribution and value support one, else None.

    ``reference`` maps numeric features to training-district statistics (median, min, max).
    """
    if abs(contribution) < min_abs_contribution:
        return None
    increases = contribution > 0
    direction = "increases_risk" if increases else "reduces_risk"
    if feature in NUMERIC_REASONS:
        r = NUMERIC_REASONS[feature]
        stats = reference.get(feature)
        if not stats:
            return None
        v, med = float(value), float(stats["median"])
        best = float(stats["min"]) if r.risk_when == HIGH else float(stats["max"])
        risky_side = v > med if r.risk_when == HIGH else v < med
        protective_side = v < med if r.risk_when == HIGH else v > med
        at_best = r.best_text is not None and v == best
        if increases and risky_side:
            text = r.risk_text
        elif not increases and at_best:
            text = r.best_text
        elif not increases and protective_side:
            text = r.protective_text
        else:
            return None
        return {"code": r.code.split(":")[0], "feature": feature, "direction": direction, "text": text,
                "value": v, "training_median": round(med, 4), "contribution": round(contribution, 4)}
    if feature in CATEGORICAL_REASONS:
        r = CATEGORICAL_REASONS[feature]
        declared = r.directions.get(str(value))
        if declared is None or (declared == "risk" and not increases) or (declared == "protective" and increases):
            return None
        return {"code": r.code, "feature": feature, "direction": direction, "text": f"{r.label}: {_pretty(str(value))}",
                "value": str(value), "training_median": None, "contribution": round(contribution, 4)}
    return None
