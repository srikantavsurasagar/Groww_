"""Vector store abstraction: ChromaDB when available, local JSONL otherwise."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Sequence

from backend.app.core.config import Settings
from backend.app.models.schemas import Chunk, ChunkMetadata
from backend.app.services.corpus_io import read_chunks, read_embeddings
from backend.app.services.ingestion.embedder import cosine_similarity

logger = logging.getLogger(__name__)


class LocalVectorStore:
    """Pure-Python cosine store backed by ``chunks.jsonl`` + ``embeddings.jsonl``."""

    kind = "local"

    def __init__(self, chunks: list[Chunk], embeddings: dict[str, list[float]]) -> None:
        self._chunks = chunks
        self._embeddings = embeddings

    @classmethod
    def from_paths(cls, chunks_path: Path, embeddings_path: Path) -> "LocalVectorStore":
        return cls(read_chunks(chunks_path), read_embeddings(embeddings_path))

    def query(
        self,
        query_embedding: Sequence[float],
        top_k: int,
        where: dict[str, Any] | None = None,
    ) -> list[tuple[Chunk, float]]:
        scored: list[tuple[Chunk, float]] = []
        for chunk in self._chunks:
            if where and any(chunk.metadata.model_dump().get(key) != value for key, value in where.items()):
                continue
            embedding = self._embeddings.get(chunk.chunk_id)
            if not embedding:
                continue
            scored.append((chunk, cosine_similarity(query_embedding, embedding)))
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:top_k]

    def count(self) -> int:
        return len(self._chunks)


class ChromaVectorStore:
    """ChromaDB persistent client wrapper."""

    kind = "chroma"

    def __init__(self, client: Any, collection_name: str) -> None:
        self._client = client
        self._collection = client.get_collection(collection_name)
        self.collection_name = collection_name

    @classmethod
    def open(cls, settings: Settings, collection_name: str) -> "ChromaVectorStore":
        import chromadb  # lazy heavy import

        client = chromadb.PersistentClient(path=str(settings.chroma_path))
        return cls(client, collection_name)

    def query(
        self,
        query_embedding: Sequence[float],
        top_k: int,
        where: dict[str, Any] | None = None,
    ) -> list[tuple[Chunk, float]]:
        result = self._collection.query(
            query_embeddings=[list(query_embedding)],
            n_results=top_k,
            where=where or None,
            include=["documents", "metadatas", "distances"],
        )
        ids = (result.get("ids") or [[]])[0]
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        hits: list[tuple[Chunk, float]] = []
        for index, chunk_id in enumerate(ids):
            metadata = ChunkMetadata.model_validate(metadatas[index])
            cosine = 1.0 - float(distances[index])
            chunk = Chunk(chunk_id=chunk_id, text=documents[index], metadata=metadata)
            hits.append((chunk, cosine))
        return hits

    def count(self) -> int:
        return int(self._collection.count())


def get_vector_store(settings: Settings, manifest: dict[str, Any] | None) -> LocalVectorStore | ChromaVectorStore | None:
    """Select Chroma when configured and available, else the local store."""

    preferred = (settings.retrieval.vector_store or "auto").lower()
    collection_name = (manifest or {}).get("active_collection")

    if preferred in {"auto", "chroma"} and collection_name:
        try:
            store = ChromaVectorStore.open(settings, str(collection_name))
            logger.info("vector_store_chroma", extra={"event": "vector_store_chroma"})
            return store
        except Exception as exc:  # noqa: BLE001 - fall back to local
            logger.info(
                "vector_store_fallback",
                extra={"event": "vector_store_fallback", "error_code": type(exc).__name__},
            )

    if settings.embeddings_path.exists() and settings.chunks_path.exists():
        return LocalVectorStore.from_paths(settings.chunks_path, settings.embeddings_path)

    return None
