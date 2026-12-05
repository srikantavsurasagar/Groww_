from __future__ import annotations

import pytest

from backend.app.services.corpus_io import write_chunks, write_embeddings
from backend.app.services.ingestion.embedder import HashingEmbedder
from backend.app.services.ingestion.indexer import IndexAlreadyBuilt, build_index, collection_name_for
from backend.app.services.ingestion.manifest import write_json_atomic
from backend.app.services.vectorstore import ChromaVectorStore
from backend.tests.support import make_chunk


def _prepare(settings, registry):
    embedder = HashingEmbedder(384)
    chunks = [
        make_chunk(
            registry,
            "hdfc-elss",
            "hdfc-elss:0000",
            "The lock-in period for HDFC ELSS Tax Saver Fund is 3 years from the date of investment.",
            fact_type="lock_in",
            section="Lock-in",
            index=0,
        ),
        make_chunk(
            registry,
            "hdfc-large-cap",
            "hdfc-large-cap:0000",
            "The expense ratio of HDFC Large Cap Fund is 1%.",
            fact_type="expense_ratio",
            section="Expense ratio",
            index=0,
        ),
    ]
    write_chunks(settings.chunks_path, chunks)
    write_embeddings(settings.embeddings_path, [
        {"chunk_id": chunk.chunk_id, "embedding": embedder.encode_one(chunk.text)} for chunk in chunks
    ])
    manifest = {
        "corpus_version": "test.1",
        "chunk_count": len(chunks),
        "sources": [],
    }
    write_json_atomic(settings.manifest_path, manifest)
    return chunks, embedder, manifest


def test_index_creates_versioned_collection_and_activates(settings, registry):
    chunks, embedder, manifest = _prepare(settings, registry)
    updated = build_index(settings, manifest)

    name = collection_name_for("test.1")
    assert updated["active_collection"] == name
    assert updated["chunk_count"] == len(chunks)

    store = ChromaVectorStore.open(settings, name)
    assert store.count() == len(chunks)
    hits = store.query(embedder.encode_one(chunks[0].text), top_k=1)
    assert hits[0][0].chunk_id == chunks[0].chunk_id
    metadata = hits[0][0].metadata.model_dump()
    assert all(isinstance(value, (str, int, float, bool)) for value in metadata.values())


def test_rebuilding_same_version_is_rejected(settings, registry):
    _, _, manifest = _prepare(settings, registry)
    build_index(settings, manifest)
    with pytest.raises(IndexAlreadyBuilt):
        build_index(settings, manifest)
