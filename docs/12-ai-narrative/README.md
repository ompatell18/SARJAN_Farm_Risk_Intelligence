# 12 · AI Narrative (Tier-1 OpenAI integration)

A grounded, human-in-the-loop layer that turns the engine's deterministic payload into plain-English
text. The LLM never produces numbers, scores, bands, or decisions of its own: it paraphrases the
structured engine output.

## What it adds

| Endpoint (Core API passthrough)                | Purpose                                                        | Who can call it                                          |
|-----------------------------------------------|----------------------------------------------------------------|----------------------------------------------------------|
| `POST /api/v1/narrative/brief`                | One-paragraph plain-English assessment summary                 | `LOAN_OFFICER` · `CREDIT_MANAGER` · `RISK_ANALYST` · `ADMIN` |
| `POST /api/v1/narrative/draft-comment`        | Draft decision comment, keyed to the chosen decision           | `LOAN_OFFICER` · `ADMIN`                                 |
| `POST /api/v1/narrative/override-coach`       | Override justification coach with suggested documentation list | `LOAN_OFFICER` · `ADMIN`                                 |
| `POST /api/v1/narrative/farmer-letter`        | Farmer-facing explanation in English / Hindi / Gujarati / Marathi | `LOAN_OFFICER` · `CREDIT_MANAGER` · `RISK_ANALYST` · `ADMIN` |
| `GET  /api/v1/narrative/health`               | `{enabled, model, cache_size}` — gates the UI surfaces         | Any Kshetrapal role                                          |

Every one of these returns a `NarrativeResponse { text, meta: { kind, model, cached, prompt_tokens,
completion_tokens, duration_ms, generated_at } }`. The UI only shows AI cards when
`/narrative/health` reports `enabled: true`.

## Architecture

```
React app ──► Java core-api (Keycloak + rate limit) ──► FastAPI engine ──► OpenAI
             /api/v1/narrative/*           /api/v1/narrative/*
```

* **Frontend** (`frontend/src/components/assessment/AiBrief.tsx`,
  `components/assessment/FarmerLetter.tsx`, `components/decision/OfficerAiTools.tsx`).
* **Core API passthrough** (`services/core-api/src/main/java/com/kshetrapal/coreapi/controller/NarrativeController.java`,
  `client/NarrativeEngineClient.java`, `dto/NarrativeRequests.java`). Reuses the existing engine
  `RestClient` bean, Keycloak auth, per-user rate limits.
* **Engine module** (`services/ai-geo-engine/app/narrative/`): PII scrubber, prompt templates,
  in-memory LRU cache, OpenAI SDK wrapper, service orchestrator. Routes live in
  `app/api/v1/narrative.py`; schemas in `app/schemas/narrative.py`.

## Design rules (do not bypass)

1. **Numbers come from the payload, never the LLM.** Every prompt pins the role, forbids invented
   numbers, and embeds the structured JSON as the ground truth. The LLM paraphrases wording only.
2. **PII scrub before every outbound call.** Owner names, phone numbers, Aadhaar-like 12-digit
   strings, emails and any key whose name contains `owner`, `phone`, `aadhaar`, etc. are replaced
   with `[redacted]`. See `app/narrative/pii.py`.
3. **Human-in-the-loop for every audit-visible text.** The officer must click *Use this draft* or
   edit before any AI text becomes `comments` or `overrideReason`. Nothing is written automatically.
4. **UI labels AI text as AI-drafted.** Every AI card ends with "AI-drafted · review before …".
5. **Kill switch.** `NARRATIVE_ENABLED=false` (or an empty `OPENAI_API_KEY`) makes every endpoint
   return 503 with an explanation, and the UI hides every AI surface so no card is shown without a
   backing service.
6. **Deterministic scoring, benchmarks, loan sanction % and audit integrity are untouched.** The
   LLM never gates, re-ranks, or explains the *existence* of these — only their wording.

## Configuration

See `services/ai-geo-engine/.env.example`:

```ini
NARRATIVE_ENABLED=false
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4o-mini
OPENAI_TEMPERATURE=0.3
OPENAI_MAX_TOKENS=600
OPENAI_REQUEST_TIMEOUT_S=30
NARRATIVE_CACHE_SIZE=512
```

To enable on a developer laptop:

```powershell
# in services/ai-geo-engine/.env (NOT .env.example — do not commit)
NARRATIVE_ENABLED=true
OPENAI_API_KEY=sk-...
```

Restart the engine. The Core API needs no new configuration (it reuses `KSHETRAPAL_ENGINE_BASE_URL`).

## Caching

In-memory LRU keyed on `(kind, sha256(prompt + extras))`. The same assessment viewed twice costs
nothing on the second open. Flipping the kill switch does not purge the cache; restart the engine or
call `NarrativeService.clear_cache()` in a test.

## Observability

Every narrative call logs `narrative llm model=… duration_ms=… prompt_tokens=… completion_tokens=…`
and every cache hit logs `narrative cache_hit kind=…`. Correlate with the `requestId` the Core API
adds to each request. Parcel IDs and assessment bodies are never logged.

## Tests

| Suite                                               | Count                           |
|----------------------------------------------------|---------------------------------|
| Engine `tests/test_narrative.py`                   | 16 (PII, cache, HTTP, disabled) |
| Core API `NarrativeControllerTest`                 | 12 (routes, roles, error map)  |
| Frontend `pages/__tests__/narrative.test.tsx`      | 5 (brief, letter, draft, coach, disabled) |

All suites run offline. The engine tests inject a `FakeLlmClient` so the OpenAI SDK is never
imported during tests; the Java test mocks `NarrativeEngineClient`; the vitest test mocks the
Core API over MSW.

## What's deliberately not here

* No streaming yet — a future iteration can switch brief + letter to SSE for snappier UX.
* No `ai_events` persistence table — prompt/response pairs live in logs only. The in-memory cache
  satisfies re-open UX; add persistence when a regulator asks to reproduce a specific message.
* No per-user daily token cap — Core API's existing `UserRateLimitFilter` applies request rate
  limits; add token-budget tracking when cost signal warrants it.
* No Tier-2 or Tier-3 items (dashboard briefing, docs RAG assistant, auditor assistant, field-photo
  interpretation). Build those on top of this plumbing.
