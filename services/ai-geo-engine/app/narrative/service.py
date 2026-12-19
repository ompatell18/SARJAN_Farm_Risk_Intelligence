"""Narrative service: orchestrates PII scrubbing, prompt assembly, LLM call, caching and logging.

Caching is an in-memory LRU keyed on ``(kind, sha256(payload + language + decision + note))``. Every
re-open of the same assessment returns the cached text instantly, so officers do not pay again for the
same brief, and the kill switch can be flipped without losing already-generated text.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock
from typing import Any, Callable, Literal

from app.narrative import pii, prompts
from app.narrative.client import LlmClient, LlmResult

log = logging.getLogger(__name__)

NarrativeKind = Literal[
    "brief", "draft_comment", "override_coach", "farmer_letter",
    "report_officer", "report_farmer", "report_bank",
]
LANGUAGES = ("en", "hi", "gu", "mr")
REPORT_AUDIENCES = ("officer", "farmer", "bank")


class NarrativeError(Exception):
    """Base class for narrative failures surfaced to the API layer."""


class NarrativeDisabledError(NarrativeError):
    """Raised when narrative is disabled by configuration (kill switch or missing key)."""


class NarrativeBadRequestError(NarrativeError):
    """Invalid input the caller can fix (e.g. unknown language)."""


class NarrativeUpstreamError(NarrativeError):
    """OpenAI failed or returned a malformed response."""


@dataclass(frozen=True)
class NarrativeResult:
    kind: str
    text: str
    model: str
    cached: bool
    prompt_tokens: int
    completion_tokens: int
    duration_ms: int
    generated_at: float


class _LRU:
    def __init__(self, capacity: int) -> None:
        self._capacity = max(1, capacity)
        self._data: OrderedDict[str, NarrativeResult] = OrderedDict()
        self._lock = Lock()

    def get(self, key: str) -> NarrativeResult | None:
        with self._lock:
            if key not in self._data:
                return None
            self._data.move_to_end(key)
            return self._data[key]

    def put(self, key: str, value: NarrativeResult) -> None:
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > self._capacity:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)


class NarrativeService:
    """Build-and-cache narrative text from an assessment payload.

    ``llm_factory`` is injected so tests can hand in a fake client; the default lazily constructs the
    real OpenAI-backed :class:`LlmClient` from the given settings.
    """

    def __init__(
        self,
        *,
        enabled: bool,
        api_key: str,
        model: str,
        temperature: float,
        max_tokens: int,
        request_timeout_s: float,
        cache_size: int,
        llm_factory: Callable[[], LlmClient] | None = None,
    ) -> None:
        self._enabled = enabled and bool(api_key)
        self._api_key = api_key
        self._model = model
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._request_timeout_s = request_timeout_s
        self._cache = _LRU(cache_size)
        self._llm: LlmClient | None = None
        self._llm_factory = llm_factory or self._default_factory
        self._llm_lock = Lock()

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def model(self) -> str:
        return self._model

    def health(self) -> dict[str, Any]:
        return {
            "enabled": self._enabled,
            "model": self._model if self._enabled else None,
            "cache_size": len(self._cache),
        }

    def clear_cache(self) -> None:
        self._cache.clear()

    # ── Public entry points ───────────────────────────────────────────────────

    def brief(self, assessment: dict[str, Any]) -> NarrativeResult:
        scrubbed = pii.scrub(assessment)
        messages = prompts.brief_messages(scrubbed)
        return self._run("brief", messages, cache_key_extra=())

    def draft_comment(
        self, assessment: dict[str, Any], decision: str, officer_note: str | None,
    ) -> NarrativeResult:
        if not decision:
            raise NarrativeBadRequestError("decision is required")
        scrubbed_assessment = pii.scrub(assessment)
        scrubbed_note = pii.scrub(officer_note) if officer_note else None
        messages = prompts.draft_comment_messages(scrubbed_assessment, decision, scrubbed_note)
        return self._run("draft_comment", messages, cache_key_extra=(decision, scrubbed_note or ""))

    def override_coach(
        self, assessment: dict[str, Any], decision: str, officer_reason: str | None,
    ) -> NarrativeResult:
        if not decision:
            raise NarrativeBadRequestError("decision is required")
        scrubbed_assessment = pii.scrub(assessment)
        scrubbed_reason = pii.scrub(officer_reason) if officer_reason else None
        messages = prompts.override_coach_messages(scrubbed_assessment, decision, scrubbed_reason)
        return self._run("override_coach", messages, cache_key_extra=(decision, scrubbed_reason or ""))

    def farmer_letter(
        self, assessment: dict[str, Any], language: str,
    ) -> NarrativeResult:
        if language not in LANGUAGES:
            raise NarrativeBadRequestError(
                f"language must be one of {LANGUAGES}, got {language!r}"
            )
        scrubbed = pii.scrub(assessment)
        messages = prompts.farmer_letter_messages(scrubbed, language)
        return self._run("farmer_letter", messages, cache_key_extra=(language,))

    def report(
        self,
        assessment: dict[str, Any],
        decision: dict[str, Any],
        audience: str,
        language: str,
    ) -> NarrativeResult:
        if audience not in REPORT_AUDIENCES:
            raise NarrativeBadRequestError(
                f"audience must be one of {REPORT_AUDIENCES}, got {audience!r}"
            )
        if language not in LANGUAGES:
            raise NarrativeBadRequestError(
                f"language must be one of {LANGUAGES}, got {language!r}"
            )
        if not decision:
            raise NarrativeBadRequestError("decision is required (a decision must be recorded first)")
        scrubbed_assessment = pii.scrub(assessment)
        scrubbed_decision = pii.scrub(decision)
        messages = prompts.report_messages(
            scrubbed_assessment, scrubbed_decision, audience, language,
        )
        kind: NarrativeKind = (  # type: ignore[assignment]
            "report_officer" if audience == "officer"
            else "report_farmer" if audience == "farmer"
            else "report_bank"
        )
        return self._run(kind, messages, cache_key_extra=(audience, language))

    # ── Internals ─────────────────────────────────────────────────────────────

    def _run(
        self,
        kind: NarrativeKind,
        messages: list[dict[str, str]],
        cache_key_extra: tuple[str, ...],
    ) -> NarrativeResult:
        if not self._enabled:
            raise NarrativeDisabledError(
                "Narrative generation is disabled: set NARRATIVE_ENABLED=true and OPENAI_API_KEY."
            )
        key = self._cache_key(kind, messages, cache_key_extra)
        cached = self._cache.get(key)
        if cached is not None:
            log.info("narrative cache_hit kind=%s", kind)
            return NarrativeResult(
                kind=cached.kind,
                text=cached.text,
                model=cached.model,
                cached=True,
                prompt_tokens=cached.prompt_tokens,
                completion_tokens=cached.completion_tokens,
                duration_ms=cached.duration_ms,
                generated_at=cached.generated_at,
            )
        llm = self._client()
        try:
            llm_result: LlmResult = llm.generate(messages)
        except Exception as exc:
            log.warning("narrative upstream_error kind=%s error=%s", kind, exc.__class__.__name__)
            raise NarrativeUpstreamError(
                "The narrative provider failed to respond. Please retry in a moment."
            ) from exc
        if not llm_result.text:
            raise NarrativeUpstreamError("The narrative provider returned an empty response.")
        result = NarrativeResult(
            kind=kind,
            text=llm_result.text,
            model=llm_result.model,
            cached=False,
            prompt_tokens=llm_result.prompt_tokens,
            completion_tokens=llm_result.completion_tokens,
            duration_ms=llm_result.duration_ms,
            generated_at=time.time(),
        )
        self._cache.put(key, result)
        return result

    def _client(self) -> LlmClient:
        if self._llm is None:
            with self._llm_lock:
                if self._llm is None:
                    self._llm = self._llm_factory()
        return self._llm

    def _default_factory(self) -> LlmClient:
        return LlmClient(
            api_key=self._api_key,
            model=self._model,
            temperature=self._temperature,
            max_tokens=self._max_tokens,
            request_timeout_s=self._request_timeout_s,
        )

    @staticmethod
    def _cache_key(
        kind: str, messages: list[dict[str, str]], extra: tuple[str, ...],
    ) -> str:
        blob = json.dumps(
            {"k": kind, "m": messages, "e": list(extra)},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(blob).hexdigest()
