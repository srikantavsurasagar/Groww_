"""RAG Stage 4b — scheme-aware retrieval and scoring."""

from __future__ import annotations

import logging
import threading
from typing import Any

from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import CorpusMissing
from backend.app.models.schemas import RetrievalResult, RetrievedChunk
from backend.app.services.ingestion.embedder import Embedder, get_embedder
from backend.app.services.ingestion.manifest import read_manifest
from backend.app.services.ingestion.sources import SourceRegistry, get_registry
from backend.app.services.rag.citation import AMC_SOURCE_ID, resolve_citation
from backend.app.services.rag.query import QueryContext, lexical_overlap, resolve_query
from backend.app.services.vectorstore import LocalVectorStore, ChromaVectorStore, get_vector_store

logger = logging.getLogger(__name__)

VectorStore = LocalVectorStore | ChromaVectorStore


class DebugStore:
    """Last retrieval per session, in memory only (FR-24)."""

    def __init__(self, max_entries: int = 200) -> None:
        self._lock = threading.Lock()
        self._entries: dict[str, RetrievalResult] = {}
        self._order: list[str] = []
        self._max_entries = max_entries

    def record(self, session_id: str, result: RetrievalResult) -> None:
        with self._lock:
            if session_id not in self._entries:
                self._order.append(session_id)
            self._entries[session_id] = result
            while len(self._order) > self._max_entries:
                oldest = self._order.pop(0)
                self._entries.pop(oldest, None)

    def get(self, session_id: str) -> RetrievalResult | None:
        with self._lock:
            return self._entries.get(session_id)


debug_store = DebugStore()


class Retriever:
    def __init__(
        self,
        settings: Settings | None = None,
        registry: SourceRegistry | None = None,
        store: VectorStore | None = None,
        embedder: Embedder | None = None,
        manifest: dict[str, Any] | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.registry = registry or get_registry()
        self._store = store
        self._embedder = embedder
        self._manifest = manifest
        self._lock = threading.Lock()

    # ---- lazy resources -------------------------------------------------
    def _manifest_data(self) -> dict[str, Any]:
        if self._manifest is None:
            self._manifest = read_manifest(self.settings.manifest_path)
        return self._manifest or {}

    def _resources(self) -> tuple[VectorStore, Embedder]:
        with self._lock:
            if self._store is None:
                self._store = get_vector_store(self.settings, self._manifest_data())
            if self._embedder is None:
                self._embedder = get_embedder(self.settings)
        if self._store is None:
            raise CorpusMissing("No vector store is available. Build the corpus first.")
        return self._store, self._embedder  # type: ignore[return-value]

    def warm(self) -> None:
        self._resources()

    # ---- scoring --------------------------------------------------------
    def _score(self, chunk, cosine: float, ctx: QueryContext, target_scheme: str | None) -> float:
        scheme_match = 0.0
        if target_scheme and chunk.metadata.source_id == target_scheme:
            scheme_match = 1.0
        elif ctx.is_amc_query and chunk.metadata.source_id == AMC_SOURCE_ID:
            scheme_match = 1.0
        fact_match = 1.0 if chunk.metadata.fact_type in ctx.fact_types else 0.0
        lexical = lexical_overlap(ctx.tokens, chunk.text)
        return (
            cosine
            + self.settings.retrieval.scheme_boost * scheme_match
            + self.settings.retrieval.fact_type_boost * fact_match
            + self.settings.retrieval.lexical_boost * lexical
        )

    def _query_store(self, store: VectorStore, embedding: list[float], where: dict[str, Any] | None):
        return store.query(embedding, self.settings.retrieval.top_k_query, where=where)

    def retrieve(self, question: str, active_scheme_id: str | None = None) -> RetrievalResult:
        ctx = resolve_query(question, active_scheme_id, self.registry)
        fact_type = ctx.fact_types[0] if ctx.fact_types else "other"

        if ctx.needs_clarification:
            return RetrievalResult(
                query=ctx.normalized,
                chunks=[],
                citation=None,
                no_context=False,
                ambiguous_schemes=ctx.ambiguous_schemes,
                active_scheme_id=active_scheme_id,
                fact_type=fact_type,
            )

        store, embedder = self._resources()
        target_scheme = ctx.target_scheme_id or ctx.active_scheme_id
        query_text = ctx.normalized
        if target_scheme:
            try:
                query_text = f"{self.registry.get_source(target_scheme).scheme_name} {query_text}"
            except Exception:  # noqa: BLE001 - unknown active scheme is ignored
                target_scheme = None
        embedding = embedder.encode_one(query_text)

        raw = self._query_store(store, embedding, {"source_id": target_scheme} if target_scheme else None)
        if target_scheme and len(raw) < 2:
            unfiltered = self._query_store(store, embedding, None)
            seen = {chunk.chunk_id for chunk, _ in raw}
            raw.extend(item for item in unfiltered if item[0].chunk_id not in seen)

        scored: list[RetrievedChunk] = []
        for chunk, cosine in raw:
            final_score = self._score(chunk, cosine, ctx, target_scheme)
            candidate = RetrievedChunk(
                chunk_id=chunk.chunk_id,
                text=chunk.text,
                metadata=chunk.metadata,
                cosine=cosine,
                final_score=final_score,
            )
            if candidate.final_score >= self.settings.retrieval.min_score and (
                candidate.cosine >= self.settings.retrieval.min_cosine
                or candidate.metadata.source_id in ctx.named_schemes
            ):
                scored.append(candidate)

        scored.sort(key=lambda item: (item.final_score, item.cosine), reverse=True)
        kept = scored[: self.settings.retrieval.top_k_context]

        # A specific fact question must land on a chunk of that fact type.
        # Otherwise answer honestly that the approved pages do not cover it.
        specific_facts = set(ctx.fact_types) - {"amc_overview"}
        if kept and specific_facts and not any(
            chunk.metadata.fact_type in specific_facts for chunk in kept
        ):
            kept = []

        if not kept:
            result = RetrievalResult(
                query=ctx.normalized,
                chunks=[],
                citation=resolve_citation([], self.registry),
                no_context=True,
                active_scheme_id=active_scheme_id,
                fact_type=fact_type,
            )
            logger.info(
                "retrieval_empty",
                extra={"event": "retrieval_empty", "intent": "FACTUAL"},
            )
            return result

        citation = resolve_citation(kept, self.registry)
        next_active = target_scheme or active_scheme_id
        if next_active == AMC_SOURCE_ID and not ctx.is_amc_query:
            next_active = active_scheme_id

        return RetrievalResult(
            query=ctx.normalized,
            chunks=kept,
            citation=citation,
            no_context=False,
            active_scheme_id=next_active,
            fact_type=fact_type,
        )
