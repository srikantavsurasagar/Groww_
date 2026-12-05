"""Small text utilities shared by chunking, formatting, and evaluation."""

from __future__ import annotations

import re

_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_WS_RE = re.compile(r"\s+")

_ABBREVIATIONS = (
    "e.g.",
    "i.e.",
    "etc.",
    "vs.",
    "Mr.",
    "Mrs.",
    "Ms.",
    "Dr.",
    "Rs.",
    "No.",
    "w.e.f.",
    "Ltd.",
    "Inc.",
)


def normalize_whitespace(text: str) -> str:
    return _WS_RE.sub(" ", text.replace("\u00a0", " ")).strip()


def strip_urls(text: str) -> str:
    return _URL_RE.sub("", text).strip()


def split_sentences(text: str) -> list[str]:
    """Split on sentence boundaries with light abbreviation protection."""

    text = normalize_whitespace(text)
    if not text:
        return []
    protected = text
    for index, abbreviation in enumerate(_ABBREVIATIONS):
        protected = protected.replace(abbreviation, abbreviation.replace(".", f"\u0000{index}\u0000"))
    parts = re.split(r"(?<=[.!?])\s+", protected)
    sentences: list[str] = []
    for part in parts:
        restored = re.sub(r"\u0000\d+\u0000", ".", part).strip()
        if restored:
            sentences.append(restored)
    return sentences


def count_sentences(text: str) -> int:
    return len(split_sentences(strip_urls(text)))


def enforce_sentence_limit(text: str, limit: int = 3) -> str:
    sentences = split_sentences(text)
    if len(sentences) <= limit:
        return text.strip()
    return " ".join(sentences[:limit]).strip()
