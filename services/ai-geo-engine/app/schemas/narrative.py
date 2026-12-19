"""Request / response schemas for the narrative endpoints.

The ``assessment`` field is accepted as a free-form object (``dict``) rather than typed to
``FarmAssessmentResponse``, because the caller passes the engine result it already has. Typing it
again would force every upstream caller to keep two schema copies in lock-step; we only need its
shape to be JSON-serialisable.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


LanguageCode = Literal["en", "hi", "gu", "mr"]
DecisionCode = Literal["APPROVE", "REJECT", "REFER_FOR_REVIEW", "REQUEST_MORE_INFORMATION"]


class NarrativeMeta(_Strict):
    kind: str
    model: str
    cached: bool
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    duration_ms: int = Field(ge=0)
    generated_at: float = Field(ge=0)


class NarrativeResponse(_Strict):
    text: str
    meta: NarrativeMeta


class NarrativeHealthResponse(_Strict):
    enabled: bool
    model: str | None
    cache_size: int = Field(ge=0)


class BriefRequest(_Strict):
    assessment: dict[str, Any] = Field(description="The full engine assessment response.")


class DraftCommentRequest(_Strict):
    assessment: dict[str, Any]
    decision: DecisionCode
    officer_note: str | None = Field(default=None, max_length=2000)


class OverrideCoachRequest(_Strict):
    assessment: dict[str, Any]
    decision: DecisionCode
    officer_reason: str | None = Field(default=None, max_length=2000)


class FarmerLetterRequest(_Strict):
    assessment: dict[str, Any]
    language: LanguageCode = "en"


ReportAudience = Literal["officer", "farmer", "bank"]


class ReportRequest(_Strict):
    assessment: dict[str, Any]
    decision: dict[str, Any] = Field(
        description="The officer's recorded decision (required: a report is produced only after a decision is recorded).",
    )
    audience: ReportAudience
    language: LanguageCode = "en"
