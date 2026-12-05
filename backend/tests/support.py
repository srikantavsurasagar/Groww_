"""Shared test helpers: temp settings, synthetic chunks, deterministic embedder."""

from __future__ import annotations

import math
from pathlib import Path

from backend.app.core.config import Settings
from backend.app.models.schemas import Chunk, ChunkMetadata, RetrievedChunk
from backend.app.services.ingestion.sources import SourceRegistry

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "html"

_KEYWORDS = ("expense", "exit", "lock", "sip", "risk", "benchmark", "statement", "amc")


def make_settings(tmp_path: Path, **overrides) -> Settings:
    settings = Settings(
        project_root=tmp_path,
        corpus_dir=tmp_path / "corpus",
        chroma_path=tmp_path / "corpus" / "chroma",
    )
    settings.embedding.backend = "hash"
    settings.retrieval.vector_store = "local"
    for key, value in overrides.items():
        setattr(settings, key, value)
    return settings


def make_chunk(
    registry: SourceRegistry,
    source_id: str,
    chunk_id: str,
    text: str,
    *,
    fact_type: str = "other",
    section: str = "Other",
    index: int = 0,
) -> Chunk:
    source = registry.get_source(source_id)
    metadata = ChunkMetadata(
        source_id=source.id,
        source_url=source.url,
        page_title=source.title,
        scheme_name=source.scheme_name,
        category=source.category,
        section_heading=section,
        fact_type=fact_type,
        chunk_index=index,
        fetched_at="2026-12-05T10:00:00Z",
        corpus_version="test.1",
    )
    return Chunk(chunk_id=chunk_id, text=text, metadata=metadata)


class KeywordEmbedder:
    """Deterministic 8-dim embedder used to test ranking without a model."""

    name = "keyword-test"
    dim = len(_KEYWORDS)

    def encode_one(self, text: str) -> list[float]:
        lowered = text.lower()
        vector = [0.0] * self.dim
        for index, keyword in enumerate(_KEYWORDS):
            if keyword in lowered:
                vector[index] += 1.0
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return vector
        return [value / norm for value in vector]

    def encode(self, texts):
        return [self.encode_one(text) for text in texts]


def embeddings_for(embedder, chunks: list[Chunk]) -> dict[str, list[float]]:
    return {chunk.chunk_id: embedder.encode_one(chunk.text) for chunk in chunks}


def retrieved(chunk: Chunk, score: float, cosine: float | None = None) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk.chunk_id,
        text=chunk.text,
        metadata=chunk.metadata,
        cosine=score if cosine is None else cosine,
        final_score=score,
    )
