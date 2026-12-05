from __future__ import annotations

from backend.app.services.rag.query import detect_fact_types, normalize_query, resolve_query


def test_normalize_query_strips_control_and_collapses_whitespace():
    assert normalize_query("  What   is\tthe expense ratio?  ") == "What is the expense ratio"
    assert len(normalize_query("x" * 800)) <= 500


def test_scheme_aliases_resolve(registry):
    table = {
        "What is the expense ratio of HDFC Large Cap Fund?": "hdfc-large-cap",
        "Tell me about flexi cap": "hdfc-flexi-cap",
        "ELSS lock-in period": "hdfc-elss",
        "HDFC Midcap minimum SIP": "hdfc-mid-cap",
        "HDFC Mutual Fund AMC details": "amc-overview",
    }
    for question, expected in table.items():
        ctx = resolve_query(question, registry=registry)
        assert ctx.target_scheme_id == expected


def test_follow_up_inherits_active_scheme(registry):
    ctx = resolve_query("And its exit load?", active_scheme_id="hdfc-elss", registry=registry)
    assert ctx.named_schemes == []
    assert ctx.effective_scheme_id == "hdfc-elss"
    assert not ctx.needs_clarification


def test_generic_hdfc_fund_is_ambiguous(registry):
    ctx = resolve_query("What is the expense ratio of HDFC fund?", registry=registry)
    assert ctx.needs_clarification
    assert len(ctx.ambiguous_schemes) == 4


def test_statement_question_routes_to_amc(registry):
    ctx = resolve_query("How do I download a capital-gains statement?", registry=registry)
    assert ctx.named_schemes == ["amc-overview"]
    assert ctx.is_amc_query


def test_fact_detection():
    assert "expense_ratio" in detect_fact_types("what is the ter")
    assert "lock_in" in detect_fact_types("what is the lock in period")
    assert "benchmark" in detect_fact_types("which benchmark index")
    assert "statements" in detect_fact_types("capital gain statement")
