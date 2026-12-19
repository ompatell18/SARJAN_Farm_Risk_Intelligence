"""Tier-1 OpenAI narrative module.

Grounded, human-in-the-loop text generation over the deterministic engine payload:

* ``brief``            - plain-English one-paragraph assessment summary for the officer.
* ``draft_comment``    - decision comment draft keyed to the officer's chosen decision.
* ``override_coach``   - override justification coach that names the specific factors being overridden.
* ``farmer_letter``    - multilingual (en/hi/gu/mr) farmer-facing explanation of the outcome.

Design rules enforced here (never bypass):

1. The LLM never produces numbers of its own. Every quantitative claim must come from the structured
   engine payload passed into the prompt.
2. The score, band, red flags and findings are passed verbatim; the LLM paraphrases wording only.
3. PII (owner name, phone, village street address, long-digit ids) is scrubbed before any outbound call.
4. If ``OPENAI_API_KEY`` is unset or ``NARRATIVE_ENABLED`` is false, every endpoint returns 503 with a
   clear reason and the frontend degrades silently (no AI cards shown).
"""

from app.narrative.service import NarrativeService, NarrativeDisabledError, NarrativeError

__all__ = ["NarrativeService", "NarrativeDisabledError", "NarrativeError"]
