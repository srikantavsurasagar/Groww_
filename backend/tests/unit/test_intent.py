from __future__ import annotations

from backend.app.models.schemas import Intent
from backend.app.services.rag.intent import classify


def test_intent_classes(registry):
    cases = {
        "Should I buy HDFC Flexi Cap Fund?": Intent.ADVISORY,
        "Which fund gave the highest returns last year?": Intent.PERFORMANCE,
        "What is the expense ratio of SBI Bluechip Fund?": Intent.OUT_OF_SCOPE,
        "What is my folio balance?": Intent.OUT_OF_SCOPE,
        "hello": Intent.GREETING,
        "What is the exit load for HDFC ELSS?": Intent.FACTUAL,
        "How do I download a capital-gains statement?": Intent.FACTUAL,
    }
    for question, expected in cases.items():
        assert classify(question, registry=registry).intent == expected, question


def test_mixed_advice_and_fact_is_advisory(registry):
    result = classify("What is the exit load? Should I buy it?", registry=registry)
    assert result.intent == Intent.ADVISORY


def test_follow_up_with_active_scheme_is_factual(registry):
    result = classify("And its exit load?", active_scheme_id="hdfc-elss", registry=registry)
    assert result.intent == Intent.FACTUAL
    assert result.scheme_id == "hdfc-elss"
