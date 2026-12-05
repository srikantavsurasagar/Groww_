"""Structured, redacting JSON logging.

Rules:
- Log event names and safe metadata only.
- Never pass raw user questions, answers, prompts, or PII to a logger.
- The formatter drops any extra field not on the safe allowlist and redacts
  credentials / PII patterns from the message as defence in depth.
"""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import datetime, timezone
from typing import Any

_CREDENTIAL_PATTERNS = (
    re.compile(r"gsk_[A-Za-z0-9_\-]{8,}"),
    re.compile(r"sk-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"(?i)\b(authorization|api[_-]?key|token|secret)\b\s*[:=]\s*\S+"),
)

_PII_PATTERNS = (
    re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"),
    re.compile(r"\b(?:\+91[\s-]?)?[6-9]\d{9}\b"),
    re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"),
)

_SENSITIVE_KEYS = {
    "authorization",
    "api_key",
    "apikey",
    "token",
    "secret",
    "password",
    "groq_api_key",
    "raw_question",
    "question",
    "answer",
    "prompt",
}

# Extra LogRecord fields that are safe to serialize. Anything else is dropped.
_SAFE_EXTRA_KEYS = {
    "event",
    "request_id",
    "session_hash",
    "intent",
    "response_type",
    "source_id",
    "corpus_version",
    "status",
    "stage",
    "duration_ms",
    "total_ms",
    "top_k",
    "best_score",
    "degraded",
    "model",
    "env",
    "chunk_count",
    "http_status",
    "method",
    "path",
    "error_code",
}


def redact_text(value: str) -> str:
    redacted = value
    for pattern in _CREDENTIAL_PATTERNS:
        redacted = pattern.sub("***", redacted)
    for pattern in _PII_PATTERNS:
        redacted = pattern.sub("***", redacted)
    return redacted


def redact_value(value: Any, key: str | None = None) -> Any:
    if key is not None and key.lower() in _SENSITIVE_KEYS:
        return "***"
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {str(k): redact_value(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [redact_value(item) for item in value]
    return value


class JsonFormatter(logging.Formatter):
    """Emit one JSON object per log line with redaction applied."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_text(record.getMessage()),
        }

        for key in _SAFE_EXTRA_KEYS:
            if hasattr(record, key):
                payload[key] = redact_value(getattr(record, key), key)

        if record.exc_info:
            payload["exception"] = redact_text(self.formatException(record.exc_info))

        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str | int = "INFO") -> None:
    """Install the JSON handler once per process."""

    root = logging.getLogger()
    if getattr(root, "_growapp_configured", False):
        if isinstance(level, str):
            root.setLevel(level.upper())
        return

    handler = logging.StreamHandler(stream=sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.handlers = [handler]
    root.setLevel(level.upper() if isinstance(level, str) else level)
    root._growapp_configured = True  # type: ignore[attr-defined]


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
