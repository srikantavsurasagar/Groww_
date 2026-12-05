"""RAG Stage 4a — query normalization, scheme resolution, fact detection."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from backend.app.services.ingestion.sources import SourceRegistry

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_PUNCT_RE = re.compile(r"[^\w\s%₹.\-]")
_WS_RE = re.compile(r"\s+")

MAX_QUERY_CHARS = 500

# Deterministic alias map. The AMC alias is only used when no scheme matches.
SCHEME_ALIASES: dict[str, tuple[str, ...]] = {
    "hdfc-large-cap": ("large cap", "large-cap", "largecap", "large cap fund"),
    "hdfc-flexi-cap": ("flexi cap", "flexi-cap", "flexicap", "flexi", "hdfc equity fund"),
    "hdfc-elss": ("elss", "tax saver", "tax saver fund", "tax saving", "tax-saving"),
    "hdfc-mid-cap": ("mid cap", "mid-cap", "midcap", "mid cap fund"),
}
AMC_ALIASES = ("amc", "asset management company", "hdfc mutual fund", "fund house")
SCHEME_ORDER = ("amc-overview", "hdfc-large-cap", "hdfc-flexi-cap", "hdfc-elss", "hdfc-mid-cap")

FACT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "expense_ratio": ("expense ratio", "expense", "ter", "total expense"),
    "exit_load": ("exit load", "exit-load", "redemption charge", "redemption fee"),
    "minimum_sip": ("minimum sip", "min sip", "sip amount", "minimum monthly", "start a sip"),
    "minimum_investment": (
        "minimum investment",
        "minimum lumpsum",
        "min investment",
        "lumpsum",
        "one time investment",
    ),
    "lock_in": ("lock-in", "lock in", "lockin", "lock in period", "locked in"),
    "riskometer": ("riskometer", "risk level", "risk profile", "how risky"),
    "benchmark": ("benchmark", "benchmark index", "tracking index"),
    "statements": (
        "capital gain",
        "capital gains",
        "statement",
        "tax statement",
        "download statement",
        "account statement",
    ),
    "amc_overview": ("amc", "fund house", "asset management company", "about hdfc mutual fund"),
}

_STOPWORDS = frozenset(
    {
        "what",
        "which",
        "who",
        "when",
        "where",
        "why",
        "how",
        "is",
        "are",
        "the",
        "a",
        "an",
        "of",
        "for",
        "to",
        "in",
        "on",
        "its",
        "it",
        "do",
        "does",
        "did",
        "i",
        "my",
        "me",
        "and",
        "or",
        "be",
        "can",
        "could",
        "would",
        "should",
        "please",
        "tell",
        "about",
        "there",
        "this",
        "that",
        "with",
        "from",
        "have",
        "has",
    }
)


@dataclass
class QueryContext:
    raw: str
    normalized: str
    tokens: list[str] = field(default_factory=list)
    named_schemes: list[str] = field(default_factory=list)
    active_scheme_id: str | None = None
    ambiguous_schemes: list[str] = field(default_factory=list)
    fact_types: list[str] = field(default_factory=list)
    is_amc_query: bool = False

    @property
    def target_scheme_id(self) -> str | None:
        """The scheme to prefer during retrieval (explicit naming wins)."""

        if len(self.named_schemes) == 1:
            return self.named_schemes[0]
        if not self.named_schemes and len(self.ambiguous_schemes) == 1:
            return self.ambiguous_schemes[0]
        return None

    @property
    def effective_scheme_id(self) -> str | None:
        return self.target_scheme_id or self.active_scheme_id

    @property
    def needs_clarification(self) -> bool:
        return bool(self.ambiguous_schemes) and len(self.ambiguous_schemes) > 1


def normalize_query(text: str) -> str:
    cleaned = _CONTROL_RE.sub(" ", text or "")
    cleaned = _PUNCT_RE.sub(" ", cleaned)
    cleaned = _WS_RE.sub(" ", cleaned).strip()
    return cleaned[:MAX_QUERY_CHARS]


def _has_phrase(text: str, phrase: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text) is not None


def detect_fact_types(normalized: str) -> list[str]:
    found: list[str] = []
    for fact_type, keywords in FACT_KEYWORDS.items():
        if any(_has_phrase(normalized, keyword) for keyword in keywords):
            found.append(fact_type)
    return found


def detect_schemes(normalized: str, registry: SourceRegistry | None = None) -> list[str]:
    named: list[str] = []
    for source_id, aliases in SCHEME_ALIASES.items():
        if registry is not None and source_id not in registry.source_ids():
            continue
        if any(_has_phrase(normalized, alias) for alias in aliases):
            named.append(source_id)
    named.sort(key=lambda value: SCHEME_ORDER.index(value) if value in SCHEME_ORDER else 99)
    return named


def resolve_query(
    text: str,
    active_scheme_id: str | None = None,
    registry: SourceRegistry | None = None,
) -> QueryContext:
    normalized = normalize_query(text).lower()
    tokens = [token for token in re.findall(r"[a-z0-9]+", normalized) if token not in _STOPWORDS]
    fact_types = detect_fact_types(normalized)
    named = detect_schemes(normalized, registry)
    is_amc = any(_has_phrase(normalized, alias) for alias in AMC_ALIASES)
    ambiguous: list[str] = []

    if named:
        # A scheme name overrides the AMC alias ("HDFC Mutual Fund ELSS ...").
        is_amc = False
    elif is_amc:
        named = ["amc-overview"]
    elif "statements" in fact_types and not active_scheme_id:
        # Statement/download questions route to the AMC page.
        named = ["amc-overview"]
        is_amc = True
    elif not active_scheme_id:
        scheme_facts = [fact for fact in fact_types if fact not in {"amc_overview", "statements"}]
        if scheme_facts or "fund" in normalized or "scheme" in normalized:
            ambiguous = [source for source in SCHEME_ORDER if source != "amc-overview"]

    if len(named) > 1:
        ambiguous = list(named)
        named = []

    return QueryContext(
        raw=text,
        normalized=normalized,
        tokens=tokens,
        named_schemes=named if not ambiguous else [],
        active_scheme_id=active_scheme_id,
        ambiguous_schemes=ambiguous,
        fact_types=fact_types,
        is_amc_query=is_amc or named == ["amc-overview"],
    )


def lexical_overlap(tokens: list[str], text: str) -> float:
    if not tokens:
        return 0.0
    haystack = text.lower()
    hits = sum(1 for token in set(tokens) if token in haystack)
    return min(1.0, hits / max(1, len(set(tokens))))
