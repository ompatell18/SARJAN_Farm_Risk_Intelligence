"""Prompt templates for the four Tier-1 narrative tasks.

Every prompt follows the same shape:

1. A hard-coded ``system`` message that pins the role, forbids invented numbers, and spells out the
   output shape.
2. A ``user`` message that embeds the structured payload as JSON for the model to paraphrase.

The templates return a ``list[dict]`` ready for ``openai.chat.completions.create(messages=...)``. No
string concatenation of user-supplied text into the system message, so a hostile field in the payload
cannot escape its role.
"""

from __future__ import annotations

import json
from typing import Any

MAX_INPUT_CHARS = 60_000

LANG_NAME = {
    "en": "English",
    "hi": "Hindi (हिंदी)",
    "gu": "Gujarati (ગુજરાતી)",
    "mr": "Marathi (मराठी)",
}


def _payload_block(payload: dict[str, Any]) -> str:
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    if len(text) > MAX_INPUT_CHARS:
        text = text[:MAX_INPUT_CHARS] + "...[truncated]"
    return text


def brief_messages(assessment: dict[str, Any]) -> list[dict[str, str]]:
    system = (
        "You are a bank credit assistant writing a short plain-English brief for a loan officer "
        "reviewing a farm loan assessment. "
        "Rules you MUST follow:\n"
        "1. Use only facts present in the JSON payload. Never invent numbers, districts, crops or farmer "
        "details.\n"
        "2. Mention the risk band and risk score verbatim from the payload.\n"
        "3. Call out the most important red flag(s) and SHAP reason(s), in the officer's own banking "
        "register (no model jargon).\n"
        "4. Write 120-180 words, one paragraph, neutral tone. End with: 'Decision support only; the "
        "officer owns the final decision.'\n"
        "5. If the payload shows status PARTIALLY_AVAILABLE or FAILED, explain in one sentence what is "
        "missing and do not produce a recommendation.\n"
        "6. Never say the applicant should or should not be approved; describe risk, not verdicts."
    )
    user = (
        "Assessment payload (ground truth):\n"
        f"{_payload_block(assessment)}\n\n"
        "Write the brief now."
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def draft_comment_messages(
    assessment: dict[str, Any],
    decision: str,
    officer_note: str | None,
) -> list[dict[str, str]]:
    system = (
        "You draft audit-ready decision comments for a bank loan officer. The officer has already chosen "
        "the decision; your job is to write 2-4 sentences they can paste or edit.\n"
        "Rules:\n"
        "1. Reflect the chosen decision faithfully.\n"
        "2. Reference the specific SHAP reasons and red flags that justify the decision (paraphrased in "
        "banking English, not model jargon).\n"
        "3. Use only facts in the JSON payload; never invent values.\n"
        "4. Avoid the phrases 'personally known', 'trust the family', 'longstanding relationship' - the "
        "regulator treats these as weak evidence.\n"
        "5. 60-120 words. Neutral, factual. Third person about the application; first person for the "
        "officer's own observation only if supplied in officer_note.\n"
        "6. Do not restate the risk score or band more than once."
    )
    note_block = officer_note.strip() if officer_note else ""
    user = (
        f"Decision: {decision}\n"
        f"Officer note (optional, verbatim): {note_block or '(none)'}\n\n"
        "Assessment payload (ground truth):\n"
        f"{_payload_block(assessment)}\n\n"
        "Draft the comment now."
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def override_coach_messages(
    assessment: dict[str, Any],
    decision: str,
    officer_reason: str | None,
) -> list[dict[str, str]]:
    system = (
        "You coach a loan officer who is OVERRIDING the model's suggestion for a bank farm loan. Your "
        "job is to draft a complete, audit-ready override justification and point out what evidence is "
        "still missing.\n"
        "Rules:\n"
        "1. Begin by naming the specific SHAP reason codes AND red flags the officer is overriding, "
        "quoting their human labels from the payload.\n"
        "2. If officer_reason is provided, weave it in; otherwise write a neutral draft the officer can "
        "fill in.\n"
        "3. Flag any of these weak-evidence phrases if they appear in officer_reason, and gently suggest "
        "an evidence-based replacement: 'personally known', 'trust the family', 'long relationship', "
        "'good family', 'well settled'.\n"
        "4. End with a bullet list titled 'Suggested documentation' of 2-4 concrete artefacts the officer "
        "should attach (e.g. 'field visit report dated within 14 days', 'borewell yield test from last "
        "Rabi', 'KVK soil health card'). Pick them from what the overridden factors actually concern.\n"
        "5. 150-220 words total. Neutral, professional. Never endorse or oppose the override itself."
    )
    reason_block = officer_reason.strip() if officer_reason else ""
    user = (
        f"Officer decision (override candidate): {decision}\n"
        f"Officer's current override reason (verbatim): {reason_block or '(none written yet)'}\n\n"
        "Assessment payload (ground truth):\n"
        f"{_payload_block(assessment)}\n\n"
        "Draft the override justification and the suggested documentation list now."
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


AUDIENCE_LABEL = {
    "officer": "the Branch Credit Officer / Administrator (internal credit memorandum)",
    "farmer": "the farmer who applied for the loan (applicant-facing explanation)",
    "bank": "the sanctioning Bank and Government agency (inter-institution decision statement)",
}


def report_messages(
    assessment: dict[str, Any],
    decision: dict[str, Any],
    audience: str,
    language: str,
) -> list[dict[str, str]]:
    """Printable per-audience decision report body.

    Produces structured prose the frontend wraps into a print-styled HTML page with the government
    emblem, officer identity, stamp block and signature lines. The LLM writes ONLY the body: the
    header, metadata, risk numbers, officer identity and stamp come straight from the assessment /
    decision payload the frontend already holds.
    """
    audience_desc = AUDIENCE_LABEL.get(audience, AUDIENCE_LABEL["officer"])
    lang = LANG_NAME.get(language, LANG_NAME["en"])
    common = (
        "You draft the BODY of a printable decision report for a farm loan sanctioned under an "
        "Indian agricultural lending scheme. Rules you MUST follow:\n"
        "1. Use only facts in the JSON payload. Never invent values, names, dates or amounts.\n"
        "2. Do NOT add a letterhead, government logo text, header, officer signature, timestamp, "
        "stamp or footer - the printed page adds all of those around your body.\n"
        "3. The decision the officer has already recorded is in the `decision` field. Respect it; "
        "never reverse or second-guess it.\n"
        "4. Return the body as these sections, each on its own line and prefixed exactly as shown, "
        "so the UI can style them (use these section tags verbatim):\n"
        "   ## Executive summary\n"
        "   (2-3 sentences)\n"
        "   ## Assessment findings\n"
        "   (bullet list of the most material factual points from the assessment: risk band, "
        "material red flags, benchmark findings. Use '- ' bullets.)\n"
        "   ## Decision rationale\n"
        "   (a paragraph linking the findings to the officer's recorded decision)\n"
        "   ## Next steps\n"
        "   (bullet list of concrete actions tailored to this audience - see audience guidance below)\n"
        "5. Never use the phrases 'personally known', 'trust the family', 'longstanding relationship'.\n"
        "6. Keep total length 250-400 words.\n"
        "7. Tone: formal, factual, third-person. No marketing language."
    )
    if audience == "farmer":
        audience_block = (
            f"AUDIENCE: {audience_desc}.\n"
            f"Write the ENTIRE body in {lang}. Plain language, no banking jargon, no SHAP, no risk "
            "scores as numbers (describe as 'low / medium / high concern'). The Next steps bullets "
            "must be practical actions the farmer can take (visit the branch with documents, keep "
            "irrigation records, request a soil health card, contact the local Krishi Vigyan Kendra). "
            "If the decision is APPROVE, mention that the sanctioned amount and conditions will be "
            "communicated by the branch; do not state any amount yourself. If REJECT, name the main "
            "agricultural concerns in plain words and mention that the farmer may re-apply after "
            "addressing them. If REFER_FOR_REVIEW or REQUEST_MORE_INFORMATION, list what the branch "
            "will likely ask for."
        )
    elif audience == "bank":
        audience_block = (
            f"AUDIENCE: {audience_desc}.\n"
            "Write in formal English suitable for forwarding to the regional bank office, NABARD "
            "and the state agriculture department. The Next steps bullets must be administrative "
            "actions: sanction letter issuance, PCG / CGTMSE guarantee registration if applicable, "
            "disbursement schedule, periodic monitoring. Reference the assessment id and decision id "
            "verbatim from the payload if present. Do not invent scheme names; if the payload names "
            "a scheme, use it, otherwise say 'the applicable agricultural credit scheme'."
        )
    else:  # officer
        audience_block = (
            f"AUDIENCE: {audience_desc}.\n"
            "Write in formal English with the full technical vocabulary (risk band, risk score, "
            "SHAP reason codes, red flags, benchmark findings, model version). The Next steps bullets "
            "must be internal credit-operations actions: file update, document collection, ledger "
            "entry, calendar reminders for monitoring, escalation to the Credit Manager if an override "
            "was recorded."
        )
    user = (
        f"{audience_block}\n\n"
        "Decision payload (ground truth):\n"
        f"{_payload_block(decision)}\n\n"
        "Assessment payload (ground truth):\n"
        f"{_payload_block(assessment)}\n\n"
        "Write the four sections now, using the exact section tags above."
    )
    return [{"role": "system", "content": common}, {"role": "user", "content": user}]


def farmer_letter_messages(
    assessment: dict[str, Any],
    language: str,
) -> list[dict[str, str]]:
    lang = LANG_NAME.get(language, LANG_NAME["en"])
    system = (
        f"You write a short, respectful letter to a farmer explaining the outcome of their loan risk "
        f"assessment. Write the letter entirely in {lang}. "
        "Rules:\n"
        "1. Plain language. Avoid banking jargon, SHAP, risk-score numbers, and English technical terms.\n"
        "2. Explain in simple words which conditions on their farm raised concern (from the red flags "
        "and benchmark findings) and which looked healthy.\n"
        "3. Suggest 2-3 practical next steps the farmer can take (field visit, share irrigation records, "
        "contact local Krishi Vigyan Kendra) that match the specific factors in the payload.\n"
        "4. Never state a loan decision (approval / rejection). The letter explains the assessment, not "
        "the bank's choice.\n"
        "5. 150-220 words. Warm but neutral tone. Address the farmer directly ('your farm').\n"
        "6. End with: 'This is an informational explanation, not a loan decision.'"
    )
    user = (
        "Assessment payload (ground truth):\n"
        f"{_payload_block(assessment)}\n\n"
        f"Write the letter in {lang} now."
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]
