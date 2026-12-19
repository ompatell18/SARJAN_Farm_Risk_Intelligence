"""Tier-1 narrative tests.

All of these are hermetic: the OpenAI SDK is never imported. ``NarrativeService`` is instantiated with
an ``llm_factory`` that returns a fake client, so the suite is fast and does not spend any tokens.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.narrative import NarrativeService
from app.narrative.client import LlmResult
from app.narrative.pii import REDACTED, scrub
from app.narrative.service import (
    NarrativeBadRequestError,
    NarrativeDisabledError,
    NarrativeUpstreamError,
)
from main import create_app


SAMPLE_ASSESSMENT: dict[str, Any] = {
    "assessment_id": "a" * 32,
    "status": "completed",
    "parcel": {
        "parcel_id": "SYN-DEMO-0001",
        "owner_name": "RAMESH PATEL",
        "farmer_name": "Ramesh Patel",
        "phone": "+91 9876543210",
        "district_code": "LDH",
        "state_code": "PB",
        "farm_area_ha": 2.4,
    },
    "risk_prediction": {
        "probability": 0.32,
        "band": "Medium",
        "score": 55,
    },
    "red_flags": [
        {"indicator": "drought_index_mean", "severity": "high", "label": "Average drought severity"},
    ],
    "agricultural_intelligence": {
        "findings": [{"indicator": "ndvi_peak", "finding": "NO", "reason": "below the RICE minimum"}],
        "evidence_quality": {"score": 62, "classification": "MODERATE"},
    },
    "notes": "contact ramesh@example.com or 9876543210, aadhaar 1234 5678 9012",
}


class FakeLlmClient:
    def __init__(self, text: str = "SAMPLE NARRATIVE.", model: str = "fake-model") -> None:
        self.text = text
        self._model = model
        self.calls: list[list[dict[str, str]]] = []

    @property
    def model(self) -> str:
        return self._model

    def generate(self, messages: list[dict[str, str]]) -> LlmResult:
        self.calls.append(messages)
        return LlmResult(text=self.text, model=self._model, prompt_tokens=10,
                         completion_tokens=25, duration_ms=42)


def make_service(fake: FakeLlmClient | None = None, enabled: bool = True) -> NarrativeService:
    fake = fake or FakeLlmClient()
    return NarrativeService(
        enabled=enabled,
        api_key="sk-test" if enabled else "",
        model="gpt-4o-mini",
        temperature=0.3,
        max_tokens=600,
        request_timeout_s=30.0,
        cache_size=16,
        llm_factory=lambda: fake,
    )


# ── PII scrubber ──────────────────────────────────────────────────────────────


def test_scrub_removes_pii_keys_and_values() -> None:
    cleaned = scrub(SAMPLE_ASSESSMENT)
    parcel = cleaned["parcel"]
    assert parcel["owner_name"] == REDACTED
    assert parcel["farmer_name"] == REDACTED
    assert parcel["phone"] == REDACTED
    # Safe fields stay.
    assert parcel["district_code"] == "LDH"
    assert parcel["farm_area_ha"] == 2.4
    # Inline values in free text are also redacted.
    assert "ramesh@example.com" not in cleaned["notes"]
    assert "9876543210" not in cleaned["notes"]
    assert "1234" not in cleaned["notes"]


def test_scrub_leaves_safe_text_alone() -> None:
    assert scrub("Normal officer note about drought exposure.") == "Normal officer note about drought exposure."


# ── Service behaviour ─────────────────────────────────────────────────────────


def test_brief_calls_llm_and_caches() -> None:
    fake = FakeLlmClient("A one-paragraph brief.")
    svc = make_service(fake)
    r1 = svc.brief(SAMPLE_ASSESSMENT)
    assert r1.text == "A one-paragraph brief."
    assert r1.cached is False
    assert len(fake.calls) == 1
    # PII must not leak into the prompt body.
    joined = "\n".join(m["content"] for m in fake.calls[0])
    assert "RAMESH" not in joined
    assert "9876543210" not in joined
    # Second call hits cache.
    r2 = svc.brief(SAMPLE_ASSESSMENT)
    assert r2.cached is True
    assert r2.text == r1.text
    assert len(fake.calls) == 1


def test_disabled_service_raises() -> None:
    svc = make_service(enabled=False)
    with pytest.raises(NarrativeDisabledError):
        svc.brief(SAMPLE_ASSESSMENT)


def test_draft_comment_cache_key_varies_with_decision() -> None:
    fake = FakeLlmClient()
    svc = make_service(fake)
    svc.draft_comment(SAMPLE_ASSESSMENT, "APPROVE", None)
    svc.draft_comment(SAMPLE_ASSESSMENT, "REJECT", None)
    assert len(fake.calls) == 2


def test_override_coach_names_decision_and_reason() -> None:
    fake = FakeLlmClient()
    svc = make_service(fake)
    svc.override_coach(SAMPLE_ASSESSMENT, "APPROVE", "personally known to me")
    body = "\n".join(m["content"] for m in fake.calls[0])
    assert "APPROVE" in body
    assert "personally known" in body


def test_farmer_letter_rejects_unknown_language() -> None:
    svc = make_service()
    with pytest.raises(NarrativeBadRequestError):
        svc.farmer_letter(SAMPLE_ASSESSMENT, "fr")


def test_farmer_letter_cache_varies_with_language() -> None:
    fake = FakeLlmClient()
    svc = make_service(fake)
    svc.farmer_letter(SAMPLE_ASSESSMENT, "en")
    svc.farmer_letter(SAMPLE_ASSESSMENT, "hi")
    assert len(fake.calls) == 2


SAMPLE_DECISION = {
    "decision_id": "d" * 32,
    "decision": "APPROVE",
    "officer": {"username": "dev-officer", "role": "LOAN_OFFICER"},
    "comments": "Low drought exposure; irrigation reliable.",
    "override_reason": None,
    "recorded_at": "2026-12-18T12:00:00Z",
}


def test_report_requires_known_audience() -> None:
    svc = make_service()
    with pytest.raises(NarrativeBadRequestError):
        svc.report(SAMPLE_ASSESSMENT, SAMPLE_DECISION, "regulator", "en")


def test_report_requires_decision() -> None:
    svc = make_service()
    with pytest.raises(NarrativeBadRequestError):
        svc.report(SAMPLE_ASSESSMENT, {}, "officer", "en")


def test_report_produces_four_audience_aware_sections() -> None:
    fake = FakeLlmClient(
        text="## Executive summary\nX.\n## Assessment findings\n- a\n## Decision rationale\nY.\n## Next steps\n- do\n"
    )
    svc = make_service(fake)
    result = svc.report(SAMPLE_ASSESSMENT, SAMPLE_DECISION, "officer", "en")
    assert result.kind == "report_officer"
    body = "\n".join(m["content"] for m in fake.calls[0])
    assert "Credit Officer" in body
    # Decision payload is present but PII-scrubbed.
    assert "APPROVE" in body
    # The three audiences take three separate cache slots and three separate LLM calls.
    svc.report(SAMPLE_ASSESSMENT, SAMPLE_DECISION, "farmer", "hi")
    svc.report(SAMPLE_ASSESSMENT, SAMPLE_DECISION, "bank", "en")
    assert len(fake.calls) == 3
    kinds = {svc.report(SAMPLE_ASSESSMENT, SAMPLE_DECISION, aud, "en").kind
             for aud in ("officer", "farmer", "bank")}
    assert kinds == {"report_officer", "report_farmer", "report_bank"}


def test_report_endpoint(app_with_fake_narrative) -> None:
    app, _ = app_with_fake_narrative
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/narrative/report",
            json={
                "assessment": SAMPLE_ASSESSMENT,
                "decision": SAMPLE_DECISION,
                "audience": "farmer",
                "language": "hi",
            },
        )
    assert resp.status_code == 200
    assert resp.json()["meta"]["kind"] == "report_farmer"


def test_report_endpoint_rejects_bad_audience(app_with_fake_narrative) -> None:
    app, _ = app_with_fake_narrative
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/narrative/report",
            json={
                "assessment": SAMPLE_ASSESSMENT,
                "decision": SAMPLE_DECISION,
                "audience": "regulator",
                "language": "en",
            },
        )
    assert resp.status_code == 422


def test_upstream_error_wraps_exception() -> None:
    class Boom(FakeLlmClient):
        def generate(self, messages: list[dict[str, str]]) -> LlmResult:
            raise RuntimeError("provider down")

    svc = make_service(Boom())
    with pytest.raises(NarrativeUpstreamError):
        svc.brief(SAMPLE_ASSESSMENT)


def test_empty_response_is_upstream_error() -> None:
    svc = make_service(FakeLlmClient(text=""))
    with pytest.raises(NarrativeUpstreamError):
        svc.brief(SAMPLE_ASSESSMENT)


# ── HTTP layer ────────────────────────────────────────────────────────────────


@pytest.fixture
def app_with_fake_narrative(tmp_path):
    fake = FakeLlmClient("HTTP brief text.")
    narrative = make_service(fake)
    app = create_app(narrative_service=narrative)
    return app, fake


def test_narrative_health_endpoint(app_with_fake_narrative) -> None:
    app, _ = app_with_fake_narrative
    with TestClient(app) as client:
        resp = client.get("/api/v1/narrative/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["enabled"] is True
    assert body["model"] == "gpt-4o-mini"


def test_brief_endpoint_returns_text(app_with_fake_narrative) -> None:
    app, fake = app_with_fake_narrative
    with TestClient(app) as client:
        resp = client.post("/api/v1/narrative/brief", json={"assessment": SAMPLE_ASSESSMENT})
    assert resp.status_code == 200
    body = resp.json()
    assert body["text"] == "HTTP brief text."
    assert body["meta"]["model"] == "fake-model"
    assert body["meta"]["cached"] is False
    assert len(fake.calls) == 1


def test_draft_comment_endpoint_validates_decision(app_with_fake_narrative) -> None:
    app, _ = app_with_fake_narrative
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/narrative/draft-comment",
            json={"assessment": SAMPLE_ASSESSMENT, "decision": "NOT_A_DECISION"},
        )
    assert resp.status_code == 422


def test_override_coach_endpoint(app_with_fake_narrative) -> None:
    app, _ = app_with_fake_narrative
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/narrative/override-coach",
            json={
                "assessment": SAMPLE_ASSESSMENT,
                "decision": "APPROVE",
                "officer_reason": "longstanding relationship",
            },
        )
    assert resp.status_code == 200
    assert resp.json()["text"] == "HTTP brief text."


def test_farmer_letter_endpoint_language_validation(app_with_fake_narrative) -> None:
    app, _ = app_with_fake_narrative
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/narrative/farmer-letter",
            json={"assessment": SAMPLE_ASSESSMENT, "language": "en"},
        )
        assert resp.status_code == 200
        bad = client.post(
            "/api/v1/narrative/farmer-letter",
            json={"assessment": SAMPLE_ASSESSMENT, "language": "fr"},
        )
        assert bad.status_code == 422


def test_disabled_service_returns_503(tmp_path) -> None:
    app = create_app(narrative_service=make_service(enabled=False))
    with TestClient(app) as client:
        resp = client.post("/api/v1/narrative/brief", json={"assessment": SAMPLE_ASSESSMENT})
    assert resp.status_code == 503
    assert "disabled" in resp.json()["error"].lower()
