"""RAG Stage 2 — structure-aware, fact-preserving chunking."""

from __future__ import annotations

import re
from functools import lru_cache

from backend.app.core.config import Settings
from backend.app.core.text import split_sentences
from backend.app.models.schemas import Chunk, ChunkMetadata, RawDocument

_WORD_RE = re.compile(r"\w+|[^\w\s]")


@lru_cache(maxsize=4)
def _hf_tokenizer(model_name: str):
    """Best-effort HuggingFace tokenizer; returns None when unavailable."""

    try:  # pragma: no cover - depends on optional heavy dependency
        from transformers import AutoTokenizer

        return AutoTokenizer.from_pretrained(model_name)
    except Exception:  # noqa: BLE001 - fall back to a deterministic counter
        return None


class TokenCounter:
    """Token counter using the model tokenizer when possible, else regex tokens."""

    def __init__(self, model_name: str, use_hf: bool = False) -> None:
        self._tokenizer = _hf_tokenizer(model_name) if use_hf else None

    def count(self, text: str) -> int:
        if self._tokenizer is not None:
            return len(self._tokenizer.encode(text, add_special_tokens=False))
        return len(_WORD_RE.findall(text))


def fact_type_for(heading: str, text: str, source_id: str) -> str:
    haystack = f"{heading} {text[:240]}".lower()
    if source_id == "amc-overview":
        if "capital gain" in haystack or "statement" in haystack:
            return "statements"
        return "amc_overview"
    if "expense ratio" in haystack:
        return "expense_ratio"
    if "exit load" in haystack:
        return "exit_load"
    if "minimum sip" in haystack or "min sip" in haystack:
        return "minimum_sip"
    if "minimum investment" in haystack or "lumpsum" in haystack:
        return "minimum_investment"
    if "lock-in" in haystack or "lock in" in haystack:
        return "lock_in"
    if "riskometer" in haystack or "risk level" in haystack:
        return "riskometer"
    if "benchmark" in haystack:
        return "benchmark"
    if "statement" in haystack or "capital gain" in haystack:
        return "statements"
    return "other"


def _units(text: str, counter: TokenCounter, max_tokens: int) -> list[str]:
    """Break a section into atomic units (lines) and sentence-level sub-units."""

    units: list[str] = []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        if counter.count(line) <= max_tokens:
            units.append(line)
        else:
            units.extend(sentence for sentence in split_sentences(line) if sentence)
    return units or [text.strip()]


def _tail_overlap(units: list[str], overlap_tokens: int, counter: TokenCounter) -> list[str]:
    tail: list[str] = []
    total = 0
    for unit in reversed(units):
        unit_tokens = counter.count(unit)
        if tail and total + unit_tokens > overlap_tokens:
            break
        tail.insert(0, unit)
        total += unit_tokens
    if len(tail) >= len(units):
        return []
    return tail


def _pack(
    units: list[str],
    counter: TokenCounter,
    max_tokens: int,
    min_tokens: int,
    overlap_tokens: int,
) -> list[list[str]]:
    groups: list[list[str]] = []
    current: list[str] = []
    current_tokens = 0

    def flush() -> None:
        nonlocal current, current_tokens
        if current:
            groups.append(current)
            current = _tail_overlap(current, overlap_tokens, counter)
            current_tokens = sum(counter.count(unit) for unit in current)

    for unit in units:
        unit_tokens = counter.count(unit)
        if unit_tokens > max_tokens:
            # Split an oversized atomic unit at sentence boundaries.
            for sentence in split_sentences(unit):
                sentence_tokens = counter.count(sentence)
                if current and current_tokens + sentence_tokens > max_tokens:
                    flush()
                if current_tokens + sentence_tokens > max_tokens and not current:
                    groups.append([sentence])
                    current, current_tokens = [], 0
                    continue
                current.append(sentence)
                current_tokens += sentence_tokens
            continue
        if current and current_tokens + unit_tokens > max_tokens:
            flush()
            if current_tokens + unit_tokens > max_tokens:
                current, current_tokens = [], 0
        current.append(unit)
        current_tokens += unit_tokens

    if current:
        groups.append(current)

    # Merge a tiny trailing group into the previous one (same section only).
    if len(groups) > 1:
        last_tokens = sum(counter.count(unit) for unit in groups[-1])
        if last_tokens < min_tokens:
            groups[-2].extend(groups[-1])
            groups.pop()
    return groups


def chunk_document(document: RawDocument, corpus_version: str, settings: Settings) -> list[Chunk]:
    counter = TokenCounter(settings.embedding.model, use_hf=False)
    max_tokens = settings.chunking.max_chunk_tokens
    min_tokens = settings.chunking.min_chunk_tokens
    overlap_tokens = settings.chunking.overlap_tokens

    chunks: list[Chunk] = []
    index = 0
    for section in document.sections:
        heading = section.heading
        body = section.text.strip()
        if not body:
            continue
        prefix = f"{document.scheme_name} — {heading}: "
        if body.lower().startswith(document.scheme_name.lower()):
            prefix = ""

        units = _units(body, counter, max_tokens)
        groups = _pack(units, counter, max_tokens, min_tokens, overlap_tokens)
        for group in groups:
            text = (prefix + " ".join(group)).strip()
            metadata = ChunkMetadata(
                source_id=document.source_id,
                source_url=document.url,
                page_title=document.title,
                scheme_name=document.scheme_name,
                category=document.category,
                section_heading=heading,
                fact_type=fact_type_for(heading, " ".join(group), document.source_id),
                chunk_index=index,
                fetched_at=document.fetched_at,
                corpus_version=corpus_version,
            )
            chunks.append(Chunk(chunk_id=f"{document.source_id}:{index:04d}", text=text, metadata=metadata))
            index += 1
    return chunks
