"""Output-guard and formatter tests (deterministic, no model)."""

from __future__ import annotations

from backend.app.models.schemas import Citation, ResponseType
from backend.app.services.rag import templates
from backend.app.services.rag.formatter import compose_answer, extractive_body
from backend.app.services.rag.guard import (
    guard_answer,
    has_forbidden_language,
    safe_citation,
    static_response,
)
from backend.tests.support import make_chunk, retrieved


def _chunks(registry):
    return [
        make_chunk(
            registry,
            "hdfc-elss",
            "elss:lock",
            "HDFC ELSS Tax Saver Fund Direct Plan Growth — Lock-in: The lock-in period is 3 years from the date of investment.",
            fact_type="lock_in",
            section="Lock-in",
        )
    ]


def test_extractive_body_strips_context_prefix_and_uses_top_chunk_only(registry):
    chunks = _chunks(registry)
    body = extractive_body([retrieved(chunk, 0.9) for chunk in chunks])
    assert body == "The lock-in period is 3 years from the date of investment."
    assert "—" not in body


def test_forbidden_language_detected():
    assert has_forbidden_language("You should buy this fund.")
    assert has_forbidden_language("We recommend the flexi cap fund.")
    assert has_forbidden_language("Guaranteed returns of 12% per annum.")
    assert not has_forbidden_language("The expense ratio is 1%.")


def test_disallowed_citation_falls_back_to_amc(registry):
    bad = Citation(
        title="Evil",
        url="https://evil.example/fund",
        scheme="Evil",
        category="Equity",
    )
    resolved = safe_citation(bad, registry)
    assert resolved.url == registry.get_source("amc-overview").url


def test_allowed_citation_is_kept(registry):
    good = Citation(
        title="HDFC ELSS",
        url=registry.get_source("hdfc-elss").url,
        scheme="HDFC ELSS Tax Saver Fund Direct Plan Growth",
        category="ELSS",
    )
    assert safe_citation(good, registry).url == good.url


def test_guard_replaces_urls_and_applies_footer(registry):
    chunks = _chunks(registry)
    result = guard_answer(
        "The lock-in is 3 years. See https://evil.example/x for more.",
        [retrieved(chunk, 0.9) for chunk in chunks],
        Citation(
            title="HDFC ELSS",
            url=registry.get_source("hdfc-elss").url,
            scheme="HDFC ELSS Tax Saver Fund Direct Plan Growth",
            category="ELSS",
        ),
        registry,
        "2026-12-05",
    )
    assert result.response_type == ResponseType.ANSWER
    assert "evil.example" not in result.answer
    assert result.answer.endswith("Last updated from sources: 2026-12-05")


def test_guard_blocks_pii_echo(registry):
    chunks = _chunks(registry)
    result = guard_answer(
        "Your PAN is ABCDE1234F and the lock-in is 3 years.",
        [retrieved(chunk, 0.9) for chunk in chunks],
        None,
        registry,
        "2026-12-05",
    )
    assert result.response_type == ResponseType.PRIVACY
    assert result.citation is None
    assert "ABCDE1234F" not in result.answer


def test_guard_replaces_advisory_draft(registry):
    chunks = _chunks(registry)
    result = guard_answer(
        "You should invest in this fund.",
        [retrieved(chunk, 0.9) for chunk in chunks],
        None,
        registry,
        "2026-12-05",
    )
    assert result.response_type == ResponseType.REFUSAL
    assert "should invest" not in result.answer.lower()


def test_greeting_has_no_footer(registry):
    result = static_response(
        ResponseType.GREETING, templates.GREETING, registry, "2026-12-05"
    )
    assert "Last updated from sources:" not in result.answer


def test_compose_answer_puts_citation_free_body_then_footer():
    answer = compose_answer("Body.", None, "2026-12-05")
    assert answer == "Body.\n\nLast updated from sources: 2026-12-05"
