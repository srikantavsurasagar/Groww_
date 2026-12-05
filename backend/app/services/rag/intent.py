"""RAG Stage 5b — deterministic intent gate (runs before retrieval)."""

from __future__ import annotations

import re

from backend.app.models.schemas import Intent, IntentResult
from backend.app.services.ingestion.sources import SourceRegistry
from backend.app.services.rag.query import resolve_query

_ADVISORY_PHRASES = (
    "should i",
    "should we",
    "should you",
    "buy",
    "sell",
    "invest in",
    "investing in",
    "recommend",
    "recommendation",
    "best fund",
    "best scheme",
    "good investment",
    "worth it",
    "worth investing",
    "hold or exit",
    "suggest",
    "advice",
    "which fund should",
    "is it good",
    "is this good",
    "safe to invest",
)

_PERFORMANCE_PHRASES = (
    "returns",
    "return",
    "cagr",
    "xirr",
    "profit",
    "performance",
    "beat the",
    "outperform",
    "compare returns",
    "how much will i make",
    "how much will i earn",
    "highest return",
    "best return",
    "annualised",
    "annualized",
    "past gain",
)

_OUT_OF_SCOPE_AMCS = (
    "sbi",
    "icici",
    "axis",
    "kotak",
    "nippon",
    "uti",
    "aditya birla",
    "tata",
    "dsp",
    "franklin",
    "mirae",
    "quant",
    "parag parikh",
    "motilal oswal",
    "canara robeco",
    "idfc",
    "hsbc",
    "invesco",
    "baroda",
    "bajaj",
)

_OUT_OF_SCOPE_TOPICS = (
    "stock",
    "share market",
    "crypto",
    "bitcoin",
    "fixed deposit",
    "fd rate",
    "real estate",
    "insurance",
    "income tax filing",
    "credit card",
    "loan",
    "nps",
    "ppf",
)

_ACCOUNT_PHRASES = (
    "my account",
    "my portfolio",
    "my balance",
    "my investment",
    "my folio",
    "my sip",
    "my bank",
    "my pan",
    "my aadhaar",
    "redeem my",
    "my transaction",
    "my capital gain",
)

_GREETING_RE = re.compile(
    r"^(?:hi|hello|hey|good morning|good afternoon|good evening|namaste|"
    r"what can you do|what do you do|who are you|help|start|reset)\b",
    re.IGNORECASE,
)

_GENERIC_FACTUAL = (
    "fund",
    "scheme",
    "nav",
    "aum",
    "fund size",
    "fund manager",
    "category",
    "plan",
    "launch",
    "isin",
    "details",
    "about",
    "overview",
)


def _has_phrase(text: str, phrase: str) -> bool:
    if " " in phrase:
        return phrase in text
    return re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text) is not None


def _matches(text: str, phrases: tuple[str, ...]) -> bool:
    return any(_has_phrase(text, phrase) for phrase in phrases)


def classify(
    text: str,
    active_scheme_id: str | None = None,
    registry: SourceRegistry | None = None,
) -> IntentResult:
    normalized = (text or "").strip().lower()
    ctx = resolve_query(text, active_scheme_id, registry)

    # 1. Out of scope beats everything except PII (handled before this gate).
    if _matches(normalized, _OUT_OF_SCOPE_AMCS):
        return IntentResult(intent=Intent.OUT_OF_SCOPE, confidence=0.95)
    if _matches(normalized, _OUT_OF_SCOPE_TOPICS):
        return IntentResult(intent=Intent.OUT_OF_SCOPE, confidence=0.9)
    if _matches(normalized, _ACCOUNT_PHRASES):
        return IntentResult(intent=Intent.OUT_OF_SCOPE, confidence=0.9)

    # 2. Advice, including mixed advice + factual questions.
    if _matches(normalized, _ADVISORY_PHRASES):
        return IntentResult(
            intent=Intent.ADVISORY,
            scheme_id=ctx.effective_scheme_id,
            confidence=0.9,
        )

    # 3. Performance / returns, even when phrased factually.
    if _matches(normalized, _PERFORMANCE_PHRASES):
        return IntentResult(
            intent=Intent.PERFORMANCE,
            scheme_id=ctx.effective_scheme_id,
            confidence=0.9,
        )

    # 4. Greetings and capability questions (short only).
    if _GREETING_RE.match(normalized) and len(normalized) <= 60:
        return IntentResult(intent=Intent.GREETING, confidence=0.9)

    # 5. Factual: a fact keyword plus an in-scope scheme, AMC reference, or
    #    explicit follow-up context. Bare "HDFC fund" stays factual but the
    #    retrieval layer returns the clarification signal.
    in_scope_scheme = bool(ctx.named_schemes) or bool(ctx.ambiguous_schemes)
    has_fact = bool(ctx.fact_types)
    if has_fact and (in_scope_scheme or ctx.effective_scheme_id or ctx.is_amc_query):
        return IntentResult(
            intent=Intent.FACTUAL,
            scheme_id=ctx.effective_scheme_id,
            ambiguous_schemes=ctx.ambiguous_schemes,
            confidence=0.85,
        )
    if in_scope_scheme and any(word in normalized for word in _GENERIC_FACTUAL):
        return IntentResult(
            intent=Intent.FACTUAL,
            scheme_id=ctx.effective_scheme_id,
            ambiguous_schemes=ctx.ambiguous_schemes,
            confidence=0.75,
        )
    if ctx.is_amc_query:
        return IntentResult(intent=Intent.FACTUAL, scheme_id="amc-overview", confidence=0.8)

    return IntentResult(intent=Intent.OUT_OF_SCOPE, confidence=0.6)
