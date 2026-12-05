"""RAG Stage 5a — first-pass PII detection and redaction.

The scan is deliberately conservative: it looks for well-formed identifiers and
requires nearby context for ambiguous numbers (OTP, account number). Dates,
money amounts, and expense ratios must not trigger.
"""

from __future__ import annotations

import re

from backend.app.models.schemas import PIIResult

_PAN_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{5}[0-9]{4}[A-Za-z](?![A-Za-z0-9])")
_AADHAAR_RE = re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")
_EMAIL_RE = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}(?![\w-])")
_PHONE_RE = re.compile(
    r"(?<![\d+])(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)"
)
_OTP_RE = re.compile(
    r"\b(?:otp|one[\s-]?time\s+password|verification\s+code|code)\b[^\d]{0,20}(\d{4,8})\b",
    re.IGNORECASE,
)
_ACCOUNT_RE = re.compile(
    r"\b(?:account(?:\s+number)?|a/c|acct)\b[^\d]{0,20}(\d{9,18})\b",
    re.IGNORECASE,
)

# Context-anchored patterns run first so a 12-digit account number is labelled
# as an account number rather than an Aadhaar number (both are 12 digits).
_CLASS_PATTERNS: tuple[tuple[str, re.Pattern[str], int | None], ...] = (
    ("email", _EMAIL_RE, None),
    ("pan", _PAN_RE, None),
    ("otp", _OTP_RE, 1),
    ("account_number", _ACCOUNT_RE, 1),
    ("aadhaar", _AADHAAR_RE, None),
    ("phone", _PHONE_RE, None),
)


def _spans(text: str) -> list[tuple[int, int, str]]:
    found: list[tuple[int, int, str]] = []
    for class_name, pattern, group in _CLASS_PATTERNS:
        for match in pattern.finditer(text):
            if group is not None:
                start, end = match.span(group)
            else:
                start, end = match.span()
            if start < end:
                found.append((start, end, class_name))
    return found


def _merge(spans: list[tuple[int, int, str]]) -> list[tuple[int, int, str]]:
    if not spans:
        return []
    ordered = sorted(spans, key=lambda item: (item[0], item[1]))
    merged: list[tuple[int, int, str]] = [ordered[0]]
    for start, end, class_name in ordered[1:]:
        last_start, last_end, last_class = merged[-1]
        if start <= last_end:
            merged[-1] = (last_start, max(last_end, end), last_class)
        else:
            merged.append((start, end, class_name))
    return merged


def redact(text: str, spans: list[tuple[int, int, str]]) -> str:
    if not spans:
        return text
    parts: list[str] = []
    cursor = 0
    for start, end, _ in spans:
        parts.append(text[cursor:start])
        parts.append("[redacted]")
        cursor = end
    parts.append(text[cursor:])
    return "".join(parts)


def scan(text: str) -> PIIResult:
    spans = _merge(_spans(text or ""))
    classes: list[str] = []
    for _, _, class_name in spans:
        if class_name not in classes:
            classes.append(class_name)
    return PIIResult(has_pii=bool(spans), classes=classes, redacted_text=redact(text or "", spans))


def contains_advice_text(text: str) -> bool:
    """Shared by PII/output guards for a cheap defensive check."""

    lowered = text.lower()
    return any(
        phrase in lowered
        for phrase in ("pan is", "aadhaar", "account number", "my otp", "email is")
    )
