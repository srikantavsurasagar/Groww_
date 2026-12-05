from __future__ import annotations

from backend.app.core.config import get_settings
from backend.app.services.ingestion.extractor import extract_document
from backend.app.services.ingestion.validator import validate_document


def _doc(registry, fixture_html, source_id):
    source = registry.get_source(source_id)
    return source, extract_document(source, fixture_html(source_id), "2026-12-05T10:00:00Z")


def test_elss_facts_are_extracted(registry, fixture_html):
    source, doc = _doc(registry, fixture_html, "hdfc-elss")
    headings = {section.heading for section in doc.sections}
    assert {"Expense ratio", "Exit load", "Lock-in", "Benchmark", "Riskometer", "Minimum investment"} <= headings
    assert "1.18%" in doc.text
    assert "3 years" in doc.text
    assert "NIFTY 500" in doc.text
    assert "http" not in doc.text.lower()
    assert doc.content_hash.startswith("sha256:")
    assert validate_document(doc, source, get_settings()) == []


def test_amc_key_information_table_survives(registry, fixture_html):
    _, doc = _doc(registry, fixture_html, "amc-overview")
    assert "Mutual fund name: HDFC Mutual Fund" in doc.text
    assert "<td" not in doc.text
    assert len(doc.sections) >= 2
    # The approved AMC page has no statement-download guidance; we never invent it.
    assert "capital gain" not in doc.text.lower()


def test_mid_cap_page_uses_server_side_data(registry, fixture_html):
    _, doc = _doc(registry, fixture_html, "hdfc-mid-cap")
    assert doc.scheme_name == "HDFC Mid Cap Fund Direct Growth"
    assert "NIFTY Midcap 150" in doc.text
    assert "Very High" in doc.text
    assert "₹100" in doc.text


def test_content_hash_is_stable_across_surrounding_whitespace(registry, fixture_html):
    source = registry.get_source("hdfc-elss")
    html = fixture_html("hdfc-elss")
    first = extract_document(source, html, "2026-12-05T10:00:00Z")
    second = extract_document(source, html.replace("</body>", "   \n\n</body>"), "2026-12-05T11:00:00Z")
    assert first.content_hash == second.content_hash


def test_thin_page_fails_validation(registry, settings):
    source = registry.get_source("hdfc-elss")
    doc = extract_document(source, "<html><body><h1>HDFC ELSS</h1><p>Nothing useful.</p></body></html>", "2026-12-05T10:00:00Z")
    errors = validate_document(doc, source, settings)
    assert errors
