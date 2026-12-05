from __future__ import annotations

import pytest

from backend.app.services.rag.pii import scan


@pytest.mark.parametrize(
    "text, expected_class",
    [
        ("My PAN is ABCDE1234F.", "pan"),
        ("Aadhaar 1234 5678 9012 please.", "aadhaar"),
        ("Email me at investor@example.com.", "email"),
        ("Call +91 98765 43210 now.", "phone"),
        ("The OTP is 123456.", "otp"),
        ("My account number is 123456789012.", "account_number"),
    ],
)
def test_pii_classes_are_detected_and_redacted(text, expected_class):
    result = scan(text)
    assert result.has_pii
    assert expected_class in result.classes
    assert "[redacted]" in result.redacted_text
    assert "ABCDE1234F" not in result.redacted_text


def test_non_pii_numbers_do_not_trigger():
    text = (
        "The expense ratio is 1.18% as of 2026-12-05. "
        "The minimum SIP is 500 and the NAV is 1590.956. "
        "A redemption of Rs 1,25,000 is taxed."
    )
    result = scan(text)
    assert not result.has_pii
    assert result.redacted_text == text


def test_redaction_does_not_echo_values():
    result = scan("PAN ABCDE1234F and email a@b.com")
    assert "ABCDE1234F" not in result.redacted_text
    assert "a@b.com" not in result.redacted_text
    assert result.redacted_text.count("[redacted]") == 2
