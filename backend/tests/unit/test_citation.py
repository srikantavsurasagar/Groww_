from __future__ import annotations

from backend.app.services.rag.citation import resolve_citation
from backend.tests.support import make_chunk, retrieved


def test_citation_uses_page_top_two_sum(registry):
    chunks = [
        retrieved(make_chunk(registry, "hdfc-elss", "elss:1", "a", fact_type="lock_in"), 0.6),
        retrieved(make_chunk(registry, "hdfc-elss", "elss:2", "b", fact_type="exit_load"), 0.5),
        retrieved(make_chunk(registry, "hdfc-large-cap", "large:1", "c", fact_type="lock_in"), 0.7),
        retrieved(make_chunk(registry, "hdfc-large-cap", "large:2", "d", fact_type="exit_load"), 0.1),
    ]
    citation = resolve_citation(chunks, registry)
    # large = 0.7 + 0.1 = 0.8; elss = 0.6 + 0.5 = 1.1
    assert citation.url.endswith("hdfc-elss-tax-saver-fund-direct-plan-growth")


def test_citation_ties_break_on_best_single_then_source_order(registry):
    chunks = [
        retrieved(make_chunk(registry, "hdfc-mid-cap", "mid:1", "a"), 0.4),
        retrieved(make_chunk(registry, "hdfc-large-cap", "large:1", "b"), 0.4),
    ]
    citation = resolve_citation(chunks, registry)
    assert citation.url.endswith("hdfc-large-cap-fund-direct-growth")


def test_empty_chunks_fall_back_to_amc(registry):
    citation = resolve_citation([], registry)
    assert citation.url == registry.get_source("amc-overview").url


def test_citation_is_always_allowlisted(registry):
    chunks = [
        retrieved(make_chunk(registry, "hdfc-flexi-cap", "flexi:1", "a"), 0.9),
    ]
    citation = resolve_citation(chunks, registry)
    assert citation.url in registry.allowed_urls()
