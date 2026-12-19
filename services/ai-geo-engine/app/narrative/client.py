"""Thin OpenAI chat-completions wrapper.

Isolated so tests can monkeypatch ``_chat_completion`` without importing the OpenAI SDK, and so the
service layer never imports ``openai`` directly. The real SDK is imported lazily so a missing
``openai`` package only breaks narrative endpoints, not the rest of the engine.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class LlmResult:
    text: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    duration_ms: int


class LlmClient:
    """Minimal chat-completions client.

    One instance per service; thread-safe because the underlying ``openai.OpenAI`` client is."""

    def __init__(self, api_key: str, model: str, temperature: float, max_tokens: int,
                 request_timeout_s: float):
        if not api_key:
            raise ValueError("OPENAI_API_KEY is empty")
        self._api_key = api_key
        self._model = model
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._request_timeout_s = request_timeout_s
        self._sdk_client: Any = None  # lazy

    @property
    def model(self) -> str:
        return self._model

    def generate(self, messages: list[dict[str, str]]) -> LlmResult:
        client = self._client()
        started = time.perf_counter()
        completion = client.chat.completions.create(
            model=self._model,
            messages=messages,
            temperature=self._temperature,
            max_tokens=self._max_tokens,
            timeout=self._request_timeout_s,
        )
        duration_ms = int((time.perf_counter() - started) * 1000)
        choice = completion.choices[0]
        text = (choice.message.content or "").strip()
        usage = getattr(completion, "usage", None)
        prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
        log.info(
            "narrative llm model=%s duration_ms=%d prompt_tokens=%d completion_tokens=%d",
            self._model, duration_ms, prompt_tokens, completion_tokens,
        )
        return LlmResult(
            text=text,
            model=self._model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            duration_ms=duration_ms,
        )

    def _client(self) -> Any:
        if self._sdk_client is None:
            try:
                from openai import OpenAI  # imported lazily so missing SDK breaks only this module
            except ImportError as exc:  # pragma: no cover - import-time fallback
                raise RuntimeError(
                    "openai package is not installed; add 'openai' to requirements.txt"
                ) from exc
            self._sdk_client = OpenAI(api_key=self._api_key)
        return self._sdk_client
