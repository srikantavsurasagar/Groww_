"""RAG Stage 5f — output guard and deterministic finalization."""

from __future__ import annotations

import re

from backend.app.core.text import strip_urls
from backend.app.models.schemas import Citation, GuardResult, ResponseType, RetrievedChunk
from backend.app.services.ingestion.sources import SourceRegistry
from backend.app.services.rag import pii, templates
from backend.app.services.rag.formatter import compose_answer, extractive_body, clean_body
from backend.app.services.rag.citation import AMC_SOURCE_ID

_FORBIDDEN_PATTERNS = (
    re.compile(r"\byou should\b", re.IGNORECASE),
    re.compile(r"\b(?:i|we) recommend\b", re.IGNORECASE),
    re.compile(r"\b(?:i|we) suggest\b", re.IGNORECASE),
    re.compile(r"\bbest (?:fund|scheme|investment)\b", re.IGNORECASE),
    re.compile(r"\bguaranteed\b", re.IGNORECASE),
    re.compile(r"\bassured returns?\b", re.IGNORECASE),
    re.compile(r"\bwill (?:give|generate|earn|make) (?:you )?returns?\b", re.IGNORECASE),
    re.compile(r"\b(?:buy|sell|hold) (?:this|it|now)\b", re.IGNORECASE),
    re.compile(r"\bworth investing\b", re.IGNORECASE),
    re.compile(r"\brisk[- ]free\b", re.IGNORECASE),
    re.compile(r"\b\d+(?:\.\d+)?\s*%\s*(?:return|cagr|p\.a\.|per annum)", re.IGNORECASE),
)

FOOTER_TYPES = {
    ResponseType.ANSWER,
    ResponseType.REFUSAL,
    ResponseType.PERFORMANCE_REDIRECT,
    ResponseType.OUT_OF_SCOPE,
    ResponseType.NO_ANSWER,
}


def has_forbidden_language(text: str) -> bool:
    return any(pattern.search(text) for pattern in _FORBIDDEN_PATTERNS)


def safe_citation(
    citation: Citation | None,
    registry: SourceRegistry,
    *,
    fallback_source_id: str = AMC_SOURCE_ID,
) -> Citation:
    if citation is not None:
        try:
            registry.assert_allowed_url(citation.url)
            return citation
        except Exception:  # noqa: BLE001 - any disallowed URL fails safe
            pass
    source = registry.get_source(fallback_source_id)
    return Citation(
        title=source.title,
        url=source.url,
        scheme=source.scheme_name,
        category=source.category,
    )


def _finalize(
    response_type: ResponseType,
    body: str,
    citation: Citation | None,
    last_updated: str,
    registry: SourceRegistry,
    degraded: bool = False,
) -> GuardResult:
    include_footer = response_type in FOOTER_TYPES
    answer = compose_answer(body, citation, last_updated, include_footer=include_footer)
    return GuardResult(
        response_type=response_type,
        answer=answer,
        citation=citation if response_type != ResponseType.PRIVACY else None,
        degraded=degraded,
    )


def static_response(
    response_type: ResponseType,
    body: str,
    registry: SourceRegistry,
    last_updated: str,
    *,
    cite_amc: bool = True,
    degraded: bool = False,
) -> GuardResult:
    citation = safe_citation(None, registry) if cite_amc else None
    return _finalize(response_type, body, citation, last_updated, registry, degraded=degraded)


def guard_answer(
    draft: str,
    chunks: list[RetrievedChunk],
    citation: Citation | None,
    registry: SourceRegistry,
    last_updated: str,
    *,
    degraded: bool = False,
) -> GuardResult:
    """Clean, scan, and finalize a model draft (or extractive answer)."""

    body = clean_body(strip_urls(draft or ""), limit=3)
    if not body:
        body = clean_body(extractive_body(chunks), limit=3)
        degraded = True

    if has_forbidden_language(body):
        return static_response(
            ResponseType.REFUSAL,
            templates.REFUSAL,
            registry,
            last_updated,
            degraded=degraded,
        )

    pii_result = pii.scan(body)
    if pii_result.has_pii:
        return static_response(
            ResponseType.PRIVACY,
            templates.PRIVACY,
            registry,
            last_updated,
            cite_amc=False,
            degraded=degraded,
        )

    final_citation = safe_citation(citation, registry)
    return _finalize(ResponseType.ANSWER, body, final_citation, last_updated, registry, degraded=degraded)
