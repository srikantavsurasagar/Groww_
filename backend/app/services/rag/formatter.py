"""RAG Stage 5e — deterministic answer formatting."""

from __future__ import annotations

import re

from backend.app.core.text import enforce_sentence_limit, split_sentences, strip_urls
from backend.app.models.schemas import Citation, RetrievedChunk
from backend.app.services.rag.templates import footer

_PREFIX_RE = re.compile(r"^.*? — [^:]{1,80}:\s*")


def strip_context_prefix(text: str, chunk: RetrievedChunk) -> str:
    prefix = f"{chunk.metadata.scheme_name} — {chunk.metadata.section_heading}: "
    if text.startswith(prefix):
        return text[len(prefix) :].strip()
    cleaned = _PREFIX_RE.sub("", text, count=1)
    return cleaned.strip() or text.strip()


def extractive_body(chunks: list[RetrievedChunk], limit: int = 3) -> str:
    """Take up to three factual sentences from the top chunk only.

    Using only the best chunk avoids mixing an unrelated fact into a degraded
    answer. If that chunk contains a single sentence, a one-sentence answer is
    correct and safer than padding.
    """

    if not chunks:
        return "I couldn't find this in the approved HDFC Mutual Fund pages."

    body = strip_context_prefix(chunks[0].text, chunks[0])
    sentences = split_sentences(body)
    if not sentences:
        return "I couldn't find this in the approved HDFC Mutual Fund pages."
    return strip_urls(" ".join(sentences[:limit]))


def clean_body(text: str, limit: int = 3) -> str:
    body = strip_urls(text or "")
    body = re.sub(r"\s+", " ", body).strip()
    return enforce_sentence_limit(body, limit=limit)


def compose_answer(body: str, citation: Citation | None, last_updated: str, include_footer: bool = True) -> str:
    parts = [body.strip()]
    if include_footer:
        parts.append(footer(last_updated))
    return "\n\n".join(part for part in parts if part)
