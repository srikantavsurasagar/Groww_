"""RAG Stage 5g — end-to-end orchestration: PII -> intent -> retrieval -> generation."""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass

from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import LLMTimeout, LLMUnavailable
from backend.app.models.schemas import (
    ChatResponse,
    Citation,
    GuardResult,
    Intent,
    Message,
    ResponseType,
    RetrievalResult,
)
from backend.app.services.ingestion.manifest import last_updated_date, read_manifest
from backend.app.services.ingestion.sources import SourceRegistry, get_registry
from backend.app.services.rag import pii, templates
from backend.app.services.rag.generator import LLMProvider, get_provider
from backend.app.services.rag.guard import guard_answer, safe_citation, static_response
from backend.app.services.rag.intent import classify
from backend.app.services.rag.prompt import SYSTEM_PROMPT, build_user_prompt
from backend.app.services.rag.retrieval import Retriever, debug_store
from backend.app.services.session import Session, SessionStore

logger = logging.getLogger(__name__)

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass
class PipelineDeps:
    settings: Settings
    registry: SourceRegistry
    retriever: Retriever
    sessions: SessionStore
    provider: LLMProvider | None


class ChatPipeline:
    def __init__(
        self,
        settings: Settings | None = None,
        registry: SourceRegistry | None = None,
        retriever: Retriever | None = None,
        provider: LLMProvider | None = None,
        sessions: SessionStore | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.registry = registry or get_registry()
        self.retriever = retriever or Retriever(self.settings, self.registry)
        self.provider = provider if provider is not None else get_provider(self.settings)
        self.sessions = (
            sessions
            if sessions is not None
            else SessionStore(ttl_minutes=self.settings.app.session_ttl_minutes)
        )

    # ---- helpers --------------------------------------------------------
    def _last_updated(self) -> str:
        return last_updated_date(read_manifest(self.settings.manifest_path))

    def _citation_source_id(self, citation: Citation | None) -> str | None:
        if citation is None:
            return None
        for source in self.registry.sources:
            if source.url == citation.url:
                return source.id
        return None

    def _response(
        self,
        session: Session,
        guard: GuardResult,
        *,
        source_id: str | None = None,
    ) -> ChatResponse:
        response = ChatResponse(
            session_id=session.session_id,
            message_id=str(uuid.uuid4()),
            type=guard.response_type,
            answer=guard.answer,
            citation=guard.citation,
            last_updated=self._last_updated(),
            degraded=guard.degraded,
        )
        self.sessions.append_assistant(
            session,
            guard.response_type.value,
            source_id or self._citation_source_id(guard.citation),
        )
        return response

    def _store_turn(self, session: Session, message: str, redacted: bool = False) -> None:
        self.sessions.append_user(session, "[redacted]" if redacted else message)

    # ---- main entry -----------------------------------------------------
    async def handle(self, message: str, session_id: str | None = None) -> ChatResponse:
        clean = _CONTROL_RE.sub(" ", message or "").strip()
        if not clean:
            raise ValueError("empty message")
        if len(clean) > self.settings.app.max_message_chars:
            raise ValueError("message too long")

        session = self.sessions.get_or_create(session_id)
        last_updated = self._last_updated()

        # 1. PII guard: never reaches intent, retrieval, LLM, or raw logging.
        pii_result = pii.scan(clean)
        if pii_result.has_pii:
            self._store_turn(session, clean, redacted=True)
            guard = static_response(
                ResponseType.PRIVACY,
                templates.PRIVACY,
                self.registry,
                last_updated,
                cite_amc=False,
            )
            logger.info(
                "pii_blocked",
                extra={"event": "pii_blocked", "response_type": "privacy", "classes": pii_result.classes},
            )
            return self._response(session, guard, source_id=None)

        # 2. Intent gate: static routes never touch the corpus or the model.
        intent_result = classify(clean, session.active_scheme_id, self.registry)
        static_map = {
            Intent.ADVISORY: (ResponseType.REFUSAL, templates.REFUSAL),
            Intent.PERFORMANCE: (ResponseType.PERFORMANCE_REDIRECT, templates.PERFORMANCE_REDIRECT),
            Intent.OUT_OF_SCOPE: (ResponseType.OUT_OF_SCOPE, templates.OUT_OF_SCOPE),
            Intent.GREETING: (ResponseType.GREETING, templates.GREETING),
        }
        if intent_result.intent in static_map:
            response_type, body = static_map[intent_result.intent]
            self._store_turn(session, clean)
            guard = static_response(response_type, body, self.registry, last_updated)
            logger.info(
                "static_route",
                extra={"event": "static_route", "intent": intent_result.intent.value},
            )
            return self._response(session, guard, source_id="amc-overview")

        # 3. Retrieval (no-context and clarification are deterministic).
        retrieval: RetrievalResult = self.retriever.retrieve(clean, session.active_scheme_id)
        debug_store.record(session.session_id, retrieval)
        self._store_turn(session, clean)
        self.sessions.set_active_scheme(session, retrieval.active_scheme_id)

        if retrieval.ambiguous_schemes:
            guard = static_response(
                ResponseType.CLARIFICATION,
                templates.CLARIFICATION,
                self.registry,
                last_updated,
                cite_amc=False,
            )
            logger.info("clarification", extra={"event": "clarification"})
            return self._response(session, guard)

        if retrieval.no_context:
            guard = static_response(
                ResponseType.NO_ANSWER,
                templates.NO_ANSWER,
                self.registry,
                last_updated,
            )
            logger.info(
                "no_context",
                extra={"event": "no_context", "response_type": "no_answer"},
            )
            return self._response(session, guard, source_id=self._citation_source_id(retrieval.citation))

        # 4. Generation, with deterministic extractive fallback.
        degraded = False
        draft = ""
        if self.provider is not None:
            prompt = build_user_prompt(
                clean,
                retrieval.chunks,
                self.sessions.history(session),
                self.settings.generation.max_context_chars,
            )
            messages = [
                Message(role="system", content=SYSTEM_PROMPT),
                Message(role="user", content=prompt),
            ]
            try:
                draft = await self.provider.complete(
                    messages,
                    temperature=self.settings.generation.temperature,
                    max_tokens=self.settings.generation.max_tokens,
                )
            except (LLMTimeout, LLMUnavailable):
                draft = ""
                degraded = True
            if not draft.strip():
                degraded = True
        else:
            degraded = True

        # 5. Format + output guard (citation allowlist, URL strip, PII echo,
        #    advice lexicon, 3-sentence limit).
        guard = guard_answer(
            draft,
            retrieval.chunks,
            retrieval.citation,
            self.registry,
            last_updated,
            degraded=degraded,
        )
        logger.info(
            "answer_generated",
            extra={
                "event": "answer_generated",
                "response_type": guard.response_type.value,
                "degraded": guard.degraded,
                "source_id": self._citation_source_id(retrieval.citation),
            },
        )
        return self._response(
            session,
            guard,
            source_id=self._citation_source_id(retrieval.citation),
        )
