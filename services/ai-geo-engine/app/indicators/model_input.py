"""Conversion of calculated parcel indicators into the exact Phase 3 model input.

The Phase 3 contract (``app/scoring/feature_contract.py``) defines 34 numeric features and 4
categorical features, one-hot encoded into 59 model columns in a fixed order. This module:

* maps indicator values onto those names (no renaming, adding or dropping);
* derives ``loan_amount_per_ha`` from the proposed loan amount and the geodesic parcel area when it
  is not supplied directly;
* validates the record with the Phase 3 API schema (:class:`app.schemas.risk.ParcelFeatures`), so
  ranges, types and cross-field consistency are identical to ``POST /api/v1/risk/predict``;
* encodes it with the Phase 3 encoder and checks the 59 columns and their order.

If any feature is unavailable the result has status ``unavailable`` and lists the missing features;
nothing is filled in. Identifiers and location fields are never part of the model input.
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from app.indicators.providers.base import LoanTerms
from app.schemas.risk import ParcelFeatures
from app.scoring.feature_contract import CATEGORICAL_FEATURES, MODEL_FEATURES, NUMERIC_FEATURES, encode_records

REQUIRED_FEATURES: tuple[str, ...] = (*NUMERIC_FEATURES, *CATEGORICAL_FEATURES)

#: Phase 3 defines ``loan_amount_per_ha = loan_amount_inr / farm_area_ha`` (recorded parcel area).
AREA_BASIS_RECORDED = "recorded_farm_area_ha"
AREA_BASIS_GEODESIC = "geodesic_boundary_area"


def select_model_area(*, geodesic_area_ha: float | None, recorded_area_ha: float | None,
                      boundary_supplied: bool) -> tuple[float | None, str | None]:
    """Area used for ``loan_amount_per_ha``.

    * Provider parcel used with its own recorded boundary (synthetic Phase 2 parcels): the recorded
      ``farm_area_ha`` – exactly the training definition. Phase 2 sized its boundaries with a
      spherical approximation, so their geodesic area is ~0.46 % smaller; using it would shift the
      feature away from what the model was trained on.
    * Caller-supplied boundary: its geodesic area (the only area Kshetrapal can measure for it).
    """
    if not boundary_supplied and recorded_area_ha:
        return float(recorded_area_ha), AREA_BASIS_RECORDED
    if geodesic_area_ha:
        return float(geodesic_area_ha), AREA_BASIS_GEODESIC
    return None, None


LOAN_FEATURES = ("loan_to_sof_ratio", "loan_amount_per_ha")


def build_model_input(values: dict[str, Any], *, soil_type: str | None, loan: LoanTerms | None,
                      area_ha: float | None, area_basis: str | None = None) -> dict[str, Any]:
    msgs: list[str] = []
    rec: dict[str, Any] = {f: values[f] for f in REQUIRED_FEATURES if values.get(f) is not None}
    if soil_type is not None:
        rec["soil_type"] = soil_type
    loan_basis = None
    ratio_basis = None
    loan_errors: list[dict[str, Any]] = []
    if loan is not None:
        implied = None
        if loan.scale_of_finance_inr_ha and loan.loan_amount_inr is not None and area_ha:
            # Phase 2: loan_amount_inr = farm_area_ha x scale_of_finance x loan_to_sof_ratio
            implied = float(loan.loan_amount_inr) / (float(loan.scale_of_finance_inr_ha) * area_ha)
        if loan.loan_to_sof_ratio is not None:
            rec["loan_to_sof_ratio"] = round(float(loan.loan_to_sof_ratio), 4)
            ratio_basis = "supplied loan_to_sof_ratio"
            # tolerance covers Phase 2 rounding of loan amounts to 100 INR
            if implied is not None and abs(implied - loan.loan_to_sof_ratio) > 0.01 + 0.02 * loan.loan_to_sof_ratio:
                loan_errors.append({"loc": ["loan_to_sof_ratio"], "type": "inconsistent_loan_terms",
                                    "msg": f"loan_to_sof_ratio {loan.loan_to_sof_ratio} is inconsistent with "
                                           f"loan_amount_inr / (scale_of_finance_inr_ha x area) = {implied:.4f}"})
        elif implied is not None:
            rec["loan_to_sof_ratio"] = round(implied, 4)
            ratio_basis = f"loan_amount_inr / (scale_of_finance_inr_ha x parcel area ({area_basis or AREA_BASIS_GEODESIC}))"
        if loan.loan_amount_per_ha is not None:
            rec["loan_amount_per_ha"] = round(float(loan.loan_amount_per_ha), 2)
            loan_basis = "supplied loan_amount_per_ha"
        elif loan.loan_amount_inr is not None and area_ha:
            rec["loan_amount_per_ha"] = round(float(loan.loan_amount_inr) / area_ha, 2)
            loan_basis = f"loan_amount_inr / parcel area ({area_basis or AREA_BASIS_GEODESIC})"
    if not any(f in rec for f in LOAN_FEATURES):
        msgs.append("Proposed loan terms not provided: loan_to_sof_ratio and loan_amount_per_ha are required")

    missing = [f for f in REQUIRED_FEATURES if f not in rec]
    base = {"expected_feature_count": len(MODEL_FEATURES), "required_input_fields": len(REQUIRED_FEATURES),
            "loan_amount_per_ha_basis": loan_basis, "loan_to_sof_ratio_basis": ratio_basis}
    if loan_errors:
        return {**base, "status": "invalid", "features": None, "missing_features": missing, "errors": loan_errors,
                "messages": msgs + ["Proposed loan terms are internally inconsistent"]}
    if missing:
        return {**base, "status": "unavailable", "features": None, "missing_features": missing, "errors": [],
                "messages": msgs + ["Model input not produced: missing indicators are not imputed or substituted"]}
    try:
        validated = ParcelFeatures(**rec)
    except ValidationError as exc:
        errors = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]}
                  for e in exc.errors(include_url=False, include_input=False)]
        return {**base, "status": "invalid", "features": None, "missing_features": [], "errors": errors,
                "messages": msgs + ["Calculated indicators failed the Phase 3 input schema"]}
    features = validated.model_dump(exclude={"parcel_id"})
    features = {f: features[f] for f in REQUIRED_FEATURES}
    encoded = encode_records([features])
    if list(encoded.columns) != MODEL_FEATURES:  # defensive: contract drift would be a programming error
        raise RuntimeError("Encoded model input does not match the Phase 3 feature order")
    return {**base, "status": "ready", "features": features, "missing_features": [], "errors": [],
            "encoded_feature_count": int(encoded.shape[1]), "messages": msgs}
