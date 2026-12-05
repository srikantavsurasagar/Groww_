"""Typed application errors with stable codes and safe public messages.

Internal exception text is for logs only. API responses must expose only
``code`` and ``public_message`` so paths, prompts, and secrets never leak.
"""

from __future__ import annotations


class AppError(Exception):
    """Base class for expected application failures."""

    code: str = "app_error"
    http_status: int = 500
    public_message: str = "Something went wrong. Please try again."

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.public_message
        super().__init__(self.message)

    def detail(self) -> dict[str, str]:
        return {"code": self.code, "message": self.public_message}


class ConfigError(AppError):
    code = "config_error"
    http_status = 500
    public_message = "The service is misconfigured. Please contact the demo owner."


class DisallowedSourceError(ConfigError):
    code = "disallowed_source"
    public_message = "That source is outside the approved corpus."


class CorpusMissing(AppError):
    code = "corpus_missing"
    http_status = 503
    public_message = "The corpus is not ready. Please run the ingestion pipeline."


class LLMUnavailable(AppError):
    code = "llm_unavailable"
    http_status = 503
    public_message = "The answer service is temporarily unavailable. Please try again."


class LLMTimeout(LLMUnavailable):
    code = "llm_timeout"
    http_status = 504
    public_message = "The answer service took too long. Please try again."


class RateLimited(AppError):
    code = "rate_limited"
    http_status = 429
    public_message = "Too many requests. Please wait a moment and try again."


class Forbidden(AppError):
    code = "forbidden"
    http_status = 403
    public_message = "This endpoint is not available."


class NotImplementedFeature(AppError):
    code = "not_implemented"
    http_status = 501
    public_message = "This feature is not available yet in this build phase."
