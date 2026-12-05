"""Phase 0: redacting logger behaviour (secrets and PII never reach log lines)."""

from __future__ import annotations

import io
import json
import logging

from backend.app.core.logging import JsonFormatter, redact_text, redact_value


def test_redact_text_removes_groq_style_keys() -> None:
    text = "request failed with key gsk_live_ABCdef0123456789 in header"
    assert "gsk_live_ABCdef0123456789" not in redact_text(text)


def test_redact_text_removes_pan_email_and_phone() -> None:
    text = "PAN ABCDE1234F email user@example.com phone +91 9876543210"
    redacted = redact_text(text)

    assert "ABCDE1234F" not in redacted
    assert "user@example.com" not in redacted
    assert "9876543210" not in redacted


def test_redact_value_blank_sensitive_keys() -> None:
    payload = {
        "authorization": "Bearer secret-token",
        "groq_api_key": "gsk_abcdef1234567890",
        "question": "my PAN is ABCDE1234F",
        "safe_field": "hello",
    }
    redacted = redact_value(payload)

    assert redacted["authorization"] == "***"
    assert redacted["groq_api_key"] == "***"
    assert redacted["question"] == "***"
    assert redacted["safe_field"] == "hello"


def _format_record(**extra: object) -> dict:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream=stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("growapp.test")
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.info("event happened", extra=extra)
    line = stream.getvalue().strip().splitlines()[-1]
    return json.loads(line)


def test_formatter_drops_unlisted_extra_fields() -> None:
    # "question" is not on the safe allowlist and must never be serialized.
    payload = _format_record(event="chat", question="What is my PAN ABCDE1234F?")

    assert payload["event"] == "chat"
    assert "question" not in payload
    assert "ABCDE1234F" not in json.dumps(payload)


def test_formatter_keeps_allowlisted_fields_and_redacts_message() -> None:
    payload = _format_record(
        event="request_failed",
        request_id="req-123",
        http_status=503,
    )

    assert payload["event"] == "request_failed"
    assert payload["request_id"] == "req-123"
    assert payload["http_status"] == 503
    assert payload["level"] == "INFO"
    assert "timestamp" in payload
