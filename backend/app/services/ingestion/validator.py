"""Validation rules for extracted documents (fail loudly, never index junk)."""

from __future__ import annotations

import re

from backend.app.core.config import Settings
from backend.app.models.schemas import RawDocument
from backend.app.services.ingestion.sources import SourceConfig

FACT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "expense_ratio": ("expense ratio",),
    "exit_load": ("exit load",),
    "minimum_investment": ("minimum sip", "minimum investment", "sip investment", "lumpsum investment"),
    "lock_in": ("lock-in", "lock in period"),
    "riskometer": ("riskometer", "risk level"),
    "benchmark": ("benchmark",),
    "statements": ("statement", "capital gain"),
}

_MIN_URL_FREE_RE = re.compile(r"https?://", re.IGNORECASE)


def fact_coverage(text: str) -> set[str]:
    lowered = text.lower()
    found: set[str] = set()
    for fact_type, keywords in FACT_KEYWORDS.items():
        if any(keyword in lowered for keyword in keywords):
            found.add(fact_type)
    return found


def validate_document(doc: RawDocument, source: SourceConfig, settings: Settings) -> list[str]:
    errors: list[str] = []
    text = doc.text
    lowered = text.lower()

    if _MIN_URL_FREE_RE.search(text):
        errors.append("document text still contains a URL")

    if len(doc.sections) < 2:
        errors.append("document has fewer than 2 sections")

    if source.id == "amc-overview":
        if "hdfc" not in lowered:
            errors.append("AMC overview does not mention HDFC")
        if len(text) < settings.ingest.min_content_chars:
            errors.append(
                f"AMC overview too short ({len(text)} < {settings.ingest.min_content_chars} chars)"
            )
        return errors

    scheme_name = doc.scheme_name or source.scheme_name
    if scheme_name.lower() not in lowered:
        # Accept either the full scheme name or the shorter fund name fragments.
        tokens = [token for token in re.split(r"\s+", scheme_name.lower()) if len(token) > 3]
        if not tokens or not all(token in lowered for token in tokens[:3]):
            errors.append("document does not contain the expected scheme name")

    if len(text) < settings.ingest.min_content_chars:
        errors.append(
            f"document too short ({len(text)} < {settings.ingest.min_content_chars} chars)"
        )

    coverage = fact_coverage(text)
    if len(coverage) < 3:
        errors.append(
            "document is missing required fact sections (found "
            + ", ".join(sorted(coverage) or ["none"])
            + ")"
        )

    return errors
