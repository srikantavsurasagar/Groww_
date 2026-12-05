"""RAG Stage 3b — build and atomically activate a versioned Chroma collection."""

from __future__ import annotations

import logging
from typing import Any

from backend.app.core.config import Settings
from backend.app.core.errors import AppError
from backend.app.models.schemas import Chunk
from backend.app.services.corpus_io import read_chunks, read_embeddings
from backend.app.services.ingestion.manifest import utc_now_iso, write_json_atomic

logger = logging.getLogger(__name__)

COLLECTION_PREFIX = "hdfc_mf_corpus_v"


class IndexAlreadyBuilt(AppError):
    code = "index_already_built"
    http_status = 409
    public_message = "This corpus version is already indexed. Re-run the ingest pipeline to rebuild."


def collection_name_for(corpus_version: str) -> str:
    return f"{COLLECTION_PREFIX}{corpus_version}"


def _flat_metadata(chunk: Chunk) -> dict[str, str | int | float | bool]:
    """Chroma only accepts flat scalar metadata values."""

    flat: dict[str, str | int | float | bool] = {}
    for key, value in chunk.metadata.model_dump().items():
        if isinstance(value, (str, int, float, bool)):
            flat[key] = value
        elif value is None:
            continue
        else:
            flat[key] = str(value)
    return flat


def _load_inputs(settings: Settings) -> tuple[list[Chunk], dict[str, list[float]]]:
    chunks = read_chunks(settings.chunks_path)
    if not chunks:
        raise AppError("No chunks found. Run `python -m backend.app.cli.ingest chunk` first.")
    embeddings = read_embeddings(settings.embeddings_path)
    missing = [chunk.chunk_id for chunk in chunks if not embeddings.get(chunk.chunk_id)]
    if missing:
        raise AppError(
            f"Missing embeddings for {len(missing)} chunks. "
            "Run `python -m backend.app.cli.ingest embed` first."
        )
    return chunks, embeddings


def build_index(settings: Settings, manifest: dict[str, Any]) -> dict[str, Any]:
    """Create a Chroma collection and only then update ``active_collection``."""

    import chromadb  # lazy heavy import

    corpus_version = str(manifest.get("corpus_version") or "").strip()
    if not corpus_version:
        raise AppError("Manifest has no corpus_version. Run the load and chunk stages first.")

    chunks, embeddings = _load_inputs(settings)
    name = collection_name_for(corpus_version)

    client = chromadb.PersistentClient(path=str(settings.chroma_path))
    existing = {collection.name for collection in client.list_collections()}
    if name in existing and int(client.get_collection(name).count()) > 0:
        raise IndexAlreadyBuilt(f"Collection {name} already exists with data.")

    # A zero-count leftover collection is treated as a failed prior build.
    if name in existing:
        client.delete_collection(name)

    collection = client.create_collection(name=name, metadata={"hnsw:space": "cosine"})

    batch_size = max(1, settings.embedding.batch_size)
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        collection.add(
            ids=[chunk.chunk_id for chunk in batch],
            documents=[chunk.text for chunk in batch],
            metadatas=[_flat_metadata(chunk) for chunk in batch],
            embeddings=[embeddings[chunk.chunk_id] for chunk in batch],
        )

    count = int(collection.count())
    expected = len(chunks)
    if count != expected:
        client.delete_collection(name)
        raise AppError(f"Index validation failed: collection has {count} of {expected} chunks.")

    updated = dict(manifest)
    updated.update(
        {
            "active_collection": name,
            "indexed_at": utc_now_iso(),
            "chunk_count": expected,
            "embedding_model": settings.embedding.model,
            "embedding_dim": len(next(iter(embeddings.values()))),
        }
    )
    write_json_atomic(settings.manifest_path, updated)
    logger.info(
        "index_activated",
        extra={"event": "index_activated", "collection": name, "chunk_count": expected},
    )
    return updated
