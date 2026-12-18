"""Assessment statuses and error codes."""

from __future__ import annotations

from enum import StrEnum


class AssessmentStatus(StrEnum):
    COMPLETED = "completed"                      # indicators, prediction and explanation available
    PARTIALLY_AVAILABLE = "partially_available"  # useful information, but no safe prediction
    FAILED = "failed"                            # assessment could not be carried out


class ErrorCode(StrEnum):
    # failed
    INVALID_REQUEST = "INVALID_REQUEST"
    PARCEL_NOT_FOUND = "PARCEL_NOT_FOUND"
    INVALID_GEOMETRY = "INVALID_GEOMETRY"
    INVALID_INDICATOR_INPUT = "INVALID_INDICATOR_INPUT"
    PROVIDER_ERROR = "PROVIDER_ERROR"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    # partially_available (indicators returned, prediction withheld)
    INSUFFICIENT_INDICATOR_DATA = "INSUFFICIENT_INDICATOR_DATA"
    INVALID_MODEL_INPUT = "INVALID_MODEL_INPUT"
    INCOMPATIBLE_FEATURE_SOURCE = "INCOMPATIBLE_FEATURE_SOURCE"
    FEATURE_SCHEMA_MISMATCH = "FEATURE_SCHEMA_MISMATCH"
    PREDICTION_POINT_MISMATCH = "PREDICTION_POINT_MISMATCH"
    MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"
    EXPLANATION_FAILED = "EXPLANATION_FAILED"
    PREDICTION_FAILED = "PREDICTION_FAILED"


#: HTTP status returned by the single-parcel endpoint for a failed assessment.
FAILED_HTTP_STATUS: dict[str, int] = {
    ErrorCode.INVALID_REQUEST: 422,
    ErrorCode.PARCEL_NOT_FOUND: 404,
    ErrorCode.INVALID_GEOMETRY: 422,
    ErrorCode.INVALID_INDICATOR_INPUT: 422,
    ErrorCode.PROVIDER_ERROR: 503,
    ErrorCode.INTERNAL_ERROR: 500,
}
