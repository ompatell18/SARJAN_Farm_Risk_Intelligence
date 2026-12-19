"""PII scrubber applied before any payload leaves the process toward OpenAI.

The engine itself never sees owner names, phone numbers or Aadhaar; those live in the Java core-api's
``Parcel`` entity. The narrative endpoints accept the full assessment response straight from the client,
which may include such fields, so we strip them here as a defence in depth.

Scrubbing rules (conservative):

* Any key whose lowercase name contains one of ``PII_KEYS`` is replaced with ``"[redacted]"``.
* Any string value matching ``AADHAAR_RE`` (12 digits, with or without spaces) or ``PHONE_RE`` (10-digit
  Indian mobile with optional +91) is replaced with ``"[redacted]"``.
* Lists and dicts are walked recursively; other scalars pass through unchanged.

We deliberately keep farm identifiers (``parcel_id``, district code, state) because they carry no personal
information and are essential for grounding the narrative.
"""

from __future__ import annotations

import re
from typing import Any

PII_KEYS = (
    "owner", "farmer_name", "applicant_name", "contact_name", "phone", "mobile", "email",
    "aadhaar", "aadhar", "pan", "street", "address_line", "house_no", "khasra", "khatauni",
    "father_name", "husband_name", "spouse_name", "guardian_name",
)

AADHAAR_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
PHONE_RE = re.compile(r"(?:\+?91[\s-]?)?[6-9]\d{9}\b")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

REDACTED = "[redacted]"


def scrub(value: Any) -> Any:
    """Return a new structure with every PII key and PII-shaped string replaced by ``[redacted]``."""
    if isinstance(value, dict):
        return {
            k: (REDACTED if _is_pii_key(k) else scrub(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [scrub(v) for v in value]
    if isinstance(value, tuple):
        return tuple(scrub(v) for v in value)
    if isinstance(value, str):
        return _scrub_string(value)
    return value


def _is_pii_key(key: str) -> bool:
    low = key.lower()
    return any(tag in low for tag in PII_KEYS)


def _scrub_string(s: str) -> str:
    if not s:
        return s
    out = AADHAAR_RE.sub(REDACTED, s)
    out = PHONE_RE.sub(REDACTED, out)
    out = EMAIL_RE.sub(REDACTED, out)
    return out
