"""RAG Stage 4c — deterministic single-citation resolution."""

from __future__ import annotations

from backend.app.models.schemas import Chunk, Citation, RetrievedChunk
from backend.app.services.ingestion.sources import SourceRegistry

AMC_SOURCE_ID = "amc-overview"


def _citation_for(source_id: str, registry: SourceRegistry, chunks: list[RetrievedChunk]) -> Citation:
    source = registry.get_source(source_id)
    return Citation(
        title=source.title,
        url=source.url,
        scheme=source.scheme_name,
        category=source.category,
    )


def resolve_citation(
    chunks: list[RetrievedChunk],
    registry: SourceRegistry,
    *,
    fallback_source_id: str = AMC_SOURCE_ID,
) -> Citation:
    """Pick exactly one approved page.

    Page score = sum of its two best chunk scores. Ties break on the best single
    chunk, then on ``sources.yaml`` order.
    """

    if not chunks:
        return _citation_for(fallback_source_id, registry, chunks)

    by_source: dict[str, list[float]] = {}
    for chunk in chunks:
        by_source.setdefault(chunk.metadata.source_id, []).append(chunk.final_score)

    order = {source.id: index for index, source in enumerate(registry.sources)}

    def rank(item: tuple[str, list[float]]) -> tuple[float, float, int]:
        source_id, scores = item
        ordered = sorted(scores, reverse=True)
        page_score = sum(ordered[:2])
        best = ordered[0] if ordered else 0.0
        return (-page_score, -best, order.get(source_id, 999))

    primary = sorted(by_source.items(), key=rank)[0][0]
    return _citation_for(primary, registry, chunks)


def citation_from_chunk(chunk: Chunk, registry: SourceRegistry) -> Citation:
    return _citation_for(chunk.metadata.source_id, registry, [])
