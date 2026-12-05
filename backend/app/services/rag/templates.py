"""Fixed, compliance-safe response copy.

Answer bodies never contain URLs. The API attaches exactly one approved
citation separately, and the formatter appends the timestamp footer.
"""

from __future__ import annotations

DISCLAIMER = "Facts-only; no investment advice."

REFUSAL = (
    "I can't offer investment advice, recommendations, or buy/sell guidance. "
    "I can share factual details from the approved HDFC Mutual Fund pages, such as expense ratio, "
    "exit load, lock-in, or minimum SIP. "
    f"{DISCLAIMER}"
)

PERFORMANCE_REDIRECT = (
    "I can't provide, compare, or predict returns, performance, or profit. "
    "I can share factual scheme details such as expense ratio, exit load, riskometer, or benchmark. "
    f"{DISCLAIMER}"
)

OUT_OF_SCOPE = (
    "This assistant only covers the five approved HDFC Mutual Fund pages. "
    "I can't help with other fund houses, account-specific requests, or non-mutual-fund topics. "
    f"{DISCLAIMER}"
)

PRIVACY = (
    "I detected personal information and did not process or store it. "
    "Please don't share PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers. "
    f"{DISCLAIMER}"
)

NO_ANSWER = (
    "I couldn't find this in the approved HDFC Mutual Fund pages. "
    "The available pages cover HDFC Large Cap, Flexi Cap, ELSS Tax Saver, Mid Cap, and the AMC overview. "
    f"{DISCLAIMER}"
)

GREETING = (
    "Hello — I answer factual questions about HDFC Large Cap, Flexi Cap, ELSS Tax Saver, and Mid Cap funds. "
    "Ask about expense ratio, exit load, minimum SIP, lock-in, riskometer, or benchmark. "
    f"{DISCLAIMER}"
)

CLARIFICATION = (
    "I can answer for HDFC Large Cap Fund, HDFC Flexi Cap Fund, HDFC ELSS Tax Saver Fund, "
    "HDFC Mid Cap Fund, or the HDFC Mutual Fund AMC page. Which scheme do you mean? "
    f"{DISCLAIMER}"
)


def footer(last_updated: str) -> str:
    return f"Last updated from sources: {last_updated}"
