"""Pre-prediction checks: is the Phase 4 output a valid, compatible Phase 3 model input?

Every check is reported (passed or not). A failed *blocking* check withholds the prediction and turns
the assessment into ``partially_available``; non-blocking checks only add warnings.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from app.assessment.errors import ErrorCode
from app.indicators.model_input import AREA_BASIS_RECORDED, REQUIRED_FEATURES
from app.indicators.seasons import HISTORY_SEASONS, OUTCOME_SEASON
from app.scoring.feature_contract import FORBIDDEN_COLUMNS, MODEL_FEATURES, NUMERIC_FEATURES, encode_records

#: Phase 3 / Phase 2 definition of distance_to_market_km.
TRAINED_MARKET_DISTANCE_METHOD = "road_network"
#: Inputs that identify or locate the parcel or carry outcome information (never model inputs).
NON_INPUT_FIELDS = FORBIDDEN_COLUMNS | {"farm_area_ha", "loan_amount_inr", "scale_of_finance_inr_ha",
                                        "annual_rainfall_normal_mm"}


@dataclass
class Check:
    name: str
    passed: bool
    blocking: bool
    detail: str
    error_code: str | None = None
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def run_checks(result: dict[str, Any], *, financed_season: str,
               model_feature_names: list[str] | None,
               training_reference: dict[str, dict] | None) -> list[Check]:
    mi = result.get("model_input") or {}
    features = mi.get("features")
    checks: list[Check] = []

    # 1. All required inputs present and valid against the Phase 3 schema.
    status = mi.get("status")
    if status == "ready":
        checks.append(Check("required_features_present_and_valid", True, True,
                            f"All {len(REQUIRED_FEATURES)} input fields present and valid (Phase 3 schema)"))
    elif status == "invalid":
        checks.append(Check("required_features_present_and_valid", False, True,
                            "Model input failed validation: " + "; ".join(e["msg"] for e in mi.get("errors", [])),
                            ErrorCode.INVALID_MODEL_INPUT, {"errors": mi.get("errors", [])}))
    else:
        missing = mi.get("missing_features", list(REQUIRED_FEATURES))
        checks.append(Check("required_features_present_and_valid", False, True,
                            f"{len(missing)} required feature(s) could not be produced; missing values are not "
                            "imputed or substituted", ErrorCode.INSUFFICIENT_INDICATOR_DATA,
                            {"missing_features": missing}))

    # 2. Feature names and order: 38 API fields -> 59 encoded columns, identical to the contract.
    if features is not None:
        encoded = list(encode_records([features]).columns)
        ok = list(features) == list(REQUIRED_FEATURES) and encoded == MODEL_FEATURES
        checks.append(Check("feature_names_and_order", ok, True,
                            f"{len(features)} fields encode to {len(encoded)} columns in contract order" if ok
                            else "Encoded feature names/order differ from the Phase 3 contract",
                            None if ok else ErrorCode.FEATURE_SCHEMA_MISMATCH,
                            {"encoded_feature_count": len(encoded)}))

    # 3. The loaded model expects exactly the contract features (read-only comparison).
    if model_feature_names is not None:
        ok = list(model_feature_names) == MODEL_FEATURES
        checks.append(Check("loaded_model_feature_schema", ok, True,
                            f"Loaded model expects the {len(MODEL_FEATURES)} contract features in order" if ok
                            else f"Loaded model expects {len(model_feature_names)} features that differ from the "
                                 "contract", None if ok else ErrorCode.FEATURE_SCHEMA_MISMATCH))

    # 4. No identifiers, location or outcome fields among the inputs.
    if features is not None:
        leaked = sorted(set(features) & NON_INPUT_FIELDS)
        checks.append(Check("no_identifier_location_or_outcome_inputs", not leaked, True,
                            "No identifier, location or outcome fields in the model input" if not leaked
                            else f"Forbidden fields in model input: {leaked}",
                            None if not leaked else ErrorCode.INVALID_MODEL_INPUT))

    # 5. Prediction point: five history seasons observed, financed season not observed.
    seasons = list(result.get("observation_seasons", []))
    ok = seasons == list(HISTORY_SEASONS) and OUTCOME_SEASON not in seasons and financed_season == OUTCOME_SEASON
    checks.append(Check("prediction_point", ok, True,
                        f"Indicators use {HISTORY_SEASONS[0]}..{HISTORY_SEASONS[-1]}; financed season "
                        f"{financed_season} is unobserved (Phase 3 prediction point)" if ok
                        else "Observation window or financed season differs from the Phase 3 prediction point",
                        None if ok else ErrorCode.PREDICTION_POINT_MISMATCH,
                        {"observation_seasons": seasons, "financed_season": financed_season}))

    # 6. Market distance must use the trained (road-network) definition.
    market = (result.get("indicators") or {}).get("market_access") or {}
    if market.get("status") == "ok":
        method = (market.get("details") or {}).get("distance_to_market_method", "unspecified")
        ok = method == TRAINED_MARKET_DISTANCE_METHOD
        prov = market.get("provenance") or {}
        if ok and prov.get("source_type") == "user_supplied":
            detail = "Caller declared distance_to_market_km as road-network distance (unverified)"
        elif ok:
            detail = "distance_to_market_km uses the road-network definition the model was trained on"
        elif method == "straight_line":
            detail = ("distance_to_market_km is a straight-line distance; the model was trained on road-network "
                      "distance, so it is not used as a model feature")
        else:
            detail = ("distance_to_market_km measurement method was not declared; set "
                      "market.distance_to_market_method='road_network' only if it is a road distance")
        checks.append(Check("market_distance_definition", ok, True, detail,
                            None if ok else ErrorCode.INCOMPATIBLE_FEATURE_SOURCE,
                            {"distance_to_market_method": method, "required": TRAINED_MARKET_DISTANCE_METHOD}))

    # 7. Area basis of loan_amount_per_ha (informational).
    area = result.get("parcel_area") or {}
    basis = area.get("model_area_basis")
    checks.append(Check("loan_amount_per_ha_area_basis", basis is not None or features is None, False,
                        "Recorded farm_area_ha (the training definition)" if basis == AREA_BASIS_RECORDED
                        else "Geodesic area of the supplied boundary (no recorded area for this boundary)"
                        if basis else "No area available", None,
                        {k: area.get(k) for k in ("model_area_basis", "model_area_ha", "geodesic_area_ha",
                                                  "recorded_area_ha", "geodesic_vs_recorded_pct")}))

    # 8. Values outside the training range (extrapolation warning, not blocking).
    if features is not None and training_reference:
        outside = {}
        for f in NUMERIC_FEATURES:
            ref = training_reference.get(f)
            if ref and features.get(f) is not None and not ref["min"] <= float(features[f]) <= ref["max"]:
                outside[f] = {"value": float(features[f]), "training_min": ref["min"], "training_max": ref["max"]}
        checks.append(Check("within_training_range", not outside, False,
                            "All numeric inputs lie within the training data range" if not outside
                            else f"{len(outside)} input(s) outside the training range; the model is "
                                 "extrapolating for them", None, {"outside_training_range": outside}))
    return checks


def blocking_failures(checks: list[Check]) -> list[Check]:
    return [c for c in checks if c.blocking and not c.passed]
