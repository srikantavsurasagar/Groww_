from __future__ import annotations

from backend.app.models.schemas import RawDocument, Section
from backend.app.services.ingestion.chunker import TokenCounter, chunk_document, fact_type_for
from backend.app.services.ingestion.extractor import extract_document


def _elss_doc(registry, fixture_html, settings):
    source = registry.get_source("hdfc-elss")
    return extract_document(source, fixture_html("hdfc-elss"), "2026-12-05T10:00:00Z")


def test_fact_type_mapping_covers_every_category():
    assert fact_type_for("Expense ratio", "The expense ratio is 1%", "hdfc-elss") == "expense_ratio"
    assert fact_type_for("Exit load", "The exit load is nil", "hdfc-elss") == "exit_load"
    assert fact_type_for("Minimum investment", "The minimum SIP is 100", "hdfc-elss") == "minimum_sip"
    assert fact_type_for("Minimum investment", "The minimum lumpsum is 100", "hdfc-elss") == "minimum_investment"
    assert fact_type_for("Lock-in", "The lock-in period is 3 years", "hdfc-elss") == "lock_in"
    assert fact_type_for("Riskometer", "The risk level is high", "hdfc-elss") == "riskometer"
    assert fact_type_for("Benchmark", "The benchmark is NIFTY 500", "hdfc-elss") == "benchmark"
    assert fact_type_for("Statements", "Download a capital gain statement", "hdfc-elss") == "statements"
    assert fact_type_for("AMC overview", "HDFC Mutual Fund", "amc-overview") == "amc_overview"
    assert fact_type_for("Other", "Fund manager details", "hdfc-elss") == "other"


def test_chunks_respect_token_bounds_and_metadata(registry, fixture_html, settings):
    doc = _elss_doc(registry, fixture_html, settings)
    chunks = chunk_document(doc, "test.1", settings)
    assert chunks
    counter = TokenCounter(settings.embedding.model, use_hf=False)
    for chunk in chunks:
        assert counter.count(chunk.text) <= settings.chunking.max_chunk_tokens
        assert chunk.metadata.source_id == "hdfc-elss"
        assert chunk.metadata.source_url == doc.url
        assert chunk.metadata.scheme_name == doc.scheme_name
        assert chunk.metadata.fact_type
        assert chunk.metadata.corpus_version == "test.1"
    assert {"expense_ratio", "exit_load", "lock_in", "riskometer", "benchmark"} <= {
        chunk.metadata.fact_type for chunk in chunks
    }


def test_chunk_ids_are_stable(registry, fixture_html, settings):
    doc = _elss_doc(registry, fixture_html, settings)
    first = chunk_document(doc, "test.1", settings)
    second = chunk_document(doc, "test.1", settings)
    assert [chunk.chunk_id for chunk in first] == [chunk.chunk_id for chunk in second]
    assert [chunk.text for chunk in first] == [chunk.text for chunk in second]


def test_table_rows_stay_intact(registry, fixture_html, settings):
    source = registry.get_source("amc-overview")
    doc = extract_document(source, fixture_html("amc-overview"), "2026-12-05T10:00:00Z")
    chunks = chunk_document(doc, "test.1", settings)
    scheme_lines = [
        line
        for chunk in chunks
        for line in chunk.text.split("\n")
        if "— category" in line
    ]
    assert scheme_lines
    assert all("risk" in line for line in scheme_lines)


def test_overlap_between_adjacent_chunks_in_a_section(settings):
    lines = [f"Fact line {index}: the value is {index} percent." for index in range(40)]
    doc = RawDocument(
        source_id="hdfc-elss",
        url="https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
        title="HDFC ELSS",
        category="ELSS",
        scheme_name="HDFC ELSS Tax Saver Fund Direct Plan Growth",
        fetched_at="2026-12-05T10:00:00Z",
        content_hash="sha256:test",
        text="\n".join(lines),
        sections=[Section(heading="Expense ratio", text="\n".join(lines))],
    )
    settings.chunking.max_chunk_tokens = 60
    settings.chunking.min_chunk_tokens = 10
    settings.chunking.overlap_tokens = 15
    chunks = chunk_document(doc, "test.1", settings)
    assert len(chunks) > 1
    shared = set(chunks[0].text.split(" ")) & set(chunks[1].text.split(" "))
    assert shared
