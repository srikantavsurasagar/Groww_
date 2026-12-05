"""RAG Stage 5d — LLM provider abstraction (Groq or offline extractive)."""

from __future__ import annotations

import asyncio
import logging
from typing import Protocol

from backend.app.core.config import Settings
from backend.app.core.errors import LLMTimeout, LLMUnavailable
from backend.app.models.schemas import Message

logger = logging.getLogger(__name__)


class LLMProvider(Protocol):
    name: str

    async def complete(
        self,
        messages: list[Message],
        *,
        temperature: float,
        max_tokens: int,
    ) -> str: ...


class GroqProvider:
    """Groq's OpenAI-compatible chat completions API."""

    def __init__(self, api_key: str, settings: Settings) -> None:
        from groq import AsyncGroq

        self.name = settings.generation.model
        self._model = settings.generation.model
        self._timeout = settings.generation.timeout_seconds
        self._client = AsyncGroq(api_key=api_key, timeout=self._timeout, max_retries=0)

    async def _once(self, messages: list[Message], temperature: float, max_tokens: int) -> str:
        response = await self._client.chat.completions.create(
            model=self._model,
            messages=[message.model_dump() for message in messages],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        if not response.choices:
            return ""
        return (response.choices[0].message.content or "").strip()

    async def complete(
        self,
        messages: list[Message],
        *,
        temperature: float,
        max_tokens: int,
    ) -> str:
        from groq import APIConnectionError, APIStatusError, APITimeoutError

        for attempt in range(2):
            try:
                return await self._once(messages, temperature, max_tokens)
            except (asyncio.TimeoutError, APITimeoutError) as exc:
                if attempt == 0:
                    continue
                raise LLMTimeout(f"Groq timed out: {type(exc).__name__}") from exc
            except APIConnectionError as exc:
                if attempt == 0:
                    continue
                raise LLMUnavailable(f"Groq connection failed: {type(exc).__name__}") from exc
            except APIStatusError as exc:
                status = int(getattr(exc, "status_code", 0) or 0)
                if status in {429, 500, 502, 503, 504} and attempt == 0:
                    continue
                if status in {401, 403}:
                    raise LLMUnavailable(f"Groq auth failed: {status}") from exc
                raise LLMUnavailable(f"Groq error: {status or type(exc).__name__}") from exc
            except Exception as exc:  # noqa: BLE001 - provider boundary
                raise LLMUnavailable(f"Groq failure: {type(exc).__name__}") from exc
        raise LLMUnavailable("Groq did not return a completion.")


def get_provider(settings: Settings) -> LLMProvider | None:
    """Return a provider when configured, else ``None`` (extractive mode)."""

    provider = (settings.generation.provider or "auto").lower()
    if provider == "extractive":
        return None
    api_key = settings.groq_api_key.get_secret_value() if settings.groq_api_key else ""
    if not api_key.strip():
        if provider == "groq":
            logger.warning("groq_key_missing", extra={"event": "groq_key_missing"})
        return None
    return GroqProvider(api_key.strip(), settings)
