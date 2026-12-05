"""Corpus pipeline CLI: load -> chunk -> embed -> index.

Each RAG stage is independently runnable so the demo can show the artifact
produced at every step::

    python -m backend.app.cli.ingest load
    python -m backend.app.cli.ingest chunk
    python -m backend.app.cli.ingest embed
    python -m backend.app.cli.ingest index
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime

from backend.app.core.config import get_settings
from backend.app.models.schemas import IngestReport, IngestSourceReport
from backend.app.services.corpus_io import read_chunks, write_chunks, write_embeddings, write_raw
from backend.app.services.ingestion.chunker import chunk_document
from backend.app.services.ingestion.embedder import get_embedder, validate_vector
from backend.app.services.ingestion.extractor import extract_document
from backend.app.services.ingestion.indexer import build_index
from backend.app.services.ingestion.loader import fetch_all
from backend.app.services.ingestion.manifest import (
    next_corpus_version,
    read_manifest,
    utc_now_iso,
    write_json_atomic,
)
from backend.app.services.ingestion.sources import get_registry
from backend.app.services.ingestion.validator import validate_document

logger = logging.getLogger(__name__)


def _print_table(report: IngestReport) -> None:
    print(f"\nStage: {report.stage}")
    if report.corpus_version:
        print(f"Corpus version: {report.corpus_version}")
    header = f"{'source_id':<18} {'status':<8} {'sections':>8} {'chars':>9}  detail"
    print(header)
    print("-" * len(header))
    for source in report.sources:
        detail = source.error or source.url
        print(
            f"{source.source_id:<18} {source.status:<8} {source.sections:>8} "
            f"{source.characters:>9}  {detail}"
        )
    if report.chunk_count is not None:
        print(f"Chunks: {report.chunk_count}")


def _oldest(fetched: list[str]) -> str:
    candidates = [value for value in fetched if value]
    if not candidates:
        return utc_now_iso()
    return min(candidates, key=lambda value: datetime.fromisoformat(value.replace("Z", "+00:00")))


def run_load() -> int:
    settings = get_settings()
    registry = get_registry()
    previous = read_manifest(settings.manifest_path) or {}
    outcomes = fetch_all(settings, registry)

    reports: list[IngestSourceReport] = []
    manifest_sources: list[dict[str, object]] = []
    previous_by_id = {
        str(entry.get("source_id")): entry
        for entry in previous.get("sources", [])
        if isinstance(entry, dict)
    }
    fetched_times: list[str] = []
    failures = 0

    for outcome in outcomes:
        source = outcome.source
        if outcome.html is None:
            failures += 1
            report = IngestSourceReport(
                source_id=source.id,
                url=source.url,
                status="failed",
                error=outcome.error or "fetch failed",
            )
            reports.append(report)
            if source.id in previous_by_id:
                manifest_sources.append(previous_by_id[source.id])
            continue

        fetched_at = outcome.fetched_at or utc_now_iso()
        document = extract_document(source, outcome.html, fetched_at)
        errors = validate_document(document, source, settings)
        if errors:
            failures += 1
            reports.append(
                IngestSourceReport(
                    source_id=source.id,
                    url=source.url,
                    status="failed",
                    fetched_at=fetched_at,
                    content_hash=document.content_hash,
                    sections=len(document.sections),
                    characters=len(document.text),
                    error="; ".join(errors),
                )
            )
            if source.id in previous_by_id:
                manifest_sources.append(previous_by_id[source.id])
            continue

        write_raw(settings.raw_dir / f"{source.id}.json", document)
        fetched_times.append(fetched_at)
        reports.append(
            IngestSourceReport(
                source_id=source.id,
                url=source.url,
                status="ok",
                fetched_at=fetched_at,
                content_hash=document.content_hash,
                sections=len(document.sections),
                characters=len(document.text),
            )
        )
        manifest_sources.append(
            {
                "source_id": source.id,
                "url": source.url,
                "fetched_at": fetched_at,
                "content_hash": document.content_hash,
                "chunk_count": 0,
            }
        )

    if not fetched_times and previous.get("sources"):
        # Nothing new succeeded; keep the previous manifest untouched.
        _print_table(IngestReport(stage="load", sources=reports, corpus_version=previous.get("corpus_version")))
        print("\nNo source refreshed successfully; previous corpus left unchanged.")
        return 1

    version = next_corpus_version(previous)
    manifest = dict(previous)
    manifest.update(
        {
            "corpus_version": version,
            "built_at": utc_now_iso(),
            "oldest_fetched_at": _oldest(fetched_times) if fetched_times else previous.get("oldest_fetched_at"),
            "sources": manifest_sources,
            "chunk_count": 0,
        }
    )
    # active_collection intentionally survives a reload so the old index keeps
    # serving until the new one is validated and swapped in by `index`.
    write_json_atomic(settings.manifest_path, manifest)

    report = IngestReport(
        stage="load",
        corpus_version=version,
        sources=reports,
    )
    _print_table(report)
    print(f"\nRaw documents: {settings.raw_dir}")
    print(f"Manifest: {settings.manifest_path}")
    return 0 if failures < len(reports) else 1


def run_chunk() -> int:
    settings = get_settings()
    manifest = read_manifest(settings.manifest_path)
    if not manifest or not manifest.get("corpus_version"):
        print("No corpus version in manifest. Run `ingest load` first.", file=sys.stderr)
        return 1
    version = str(manifest["corpus_version"])

    raw_files = sorted(settings.raw_dir.glob("*.json"))
    if not raw_files:
        print("No raw documents found. Run `ingest load` first.", file=sys.stderr)
        return 1

    from backend.app.services.corpus_io import read_raw

    chunks = []
    counts: dict[str, int] = {}
    reports: list[IngestSourceReport] = []
    for path in raw_files:
        document = read_raw(path)
        document_chunks = chunk_document(document, version, settings)
        chunks.extend(document_chunks)
        counts[document.source_id] = len(document_chunks)
        reports.append(
            IngestSourceReport(
                source_id=document.source_id,
                url=document.url,
                status="ok" if document_chunks else "failed",
                fetched_at=document.fetched_at,
                content_hash=document.content_hash,
                sections=len(document.sections),
                characters=len(document.text),
                error=None if document_chunks else "no chunks produced",
            )
        )

    write_chunks(settings.chunks_path, chunks)

    source_entries = manifest.get("sources", [])
    if isinstance(source_entries, list):
        for entry in source_entries:
            if isinstance(entry, dict):
                entry["chunk_count"] = counts.get(str(entry.get("source_id")), 0)
    manifest["chunk_count"] = len(chunks)
    manifest["chunked_at"] = utc_now_iso()
    write_json_atomic(settings.manifest_path, manifest)

    _print_table(IngestReport(stage="chunk", corpus_version=version, sources=reports, chunk_count=len(chunks)))
    print(f"\nChunks file: {settings.chunks_path}")
    return 0 if chunks else 1


def run_embed() -> int:
    settings = get_settings()
    manifest = read_manifest(settings.manifest_path)
    if not manifest or not manifest.get("corpus_version"):
        print("No corpus version in manifest. Run `ingest load` and `ingest chunk`.", file=sys.stderr)
        return 1

    chunks = read_chunks(settings.chunks_path)
    if not chunks:
        print("No chunks found. Run `ingest chunk` first.", file=sys.stderr)
        return 1

    embedder = get_embedder(settings)
    rows: list[dict[str, object]] = []
    batch_size = max(1, settings.embedding.batch_size)
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        vectors = embedder.encode([chunk.text for chunk in batch])
        if len(vectors) != len(batch):
            print("Embedder returned the wrong number of vectors.", file=sys.stderr)
            return 1
        for chunk, vector in zip(batch, vectors):
            if not validate_vector(vector, len(vector)):
                print(f"Invalid embedding for {chunk.chunk_id}.", file=sys.stderr)
                return 1
            rows.append({"chunk_id": chunk.chunk_id, "embedding": vector})

    write_embeddings(settings.embeddings_path, rows)
    manifest["embedding_backend"] = embedder.name
    manifest["embedding_model"] = settings.embedding.model
    manifest["embedding_dim"] = len(rows[0]["embedding"]) if rows else 0
    manifest["embedded_at"] = utc_now_iso()
    write_json_atomic(settings.manifest_path, manifest)

    print(f"\nStage: embed")
    print(f"Backend: {embedder.name}")
    print(f"Embeddings: {len(rows)} x {manifest['embedding_dim']}")
    print(f"File: {settings.embeddings_path}")
    return 0


def run_index() -> int:
    settings = get_settings()
    manifest = read_manifest(settings.manifest_path)
    if not manifest:
        print("No manifest found. Run `ingest load` first.", file=sys.stderr)
        return 1
    try:
        updated = build_index(settings, manifest)
    except Exception as exc:  # noqa: BLE001 - CLI boundary
        print(f"\nIndex failed: {exc}", file=sys.stderr)
        return 1

    print(f"\nStage: index")
    print(f"Collection: {updated.get('active_collection')}")
    print(f"Chunks indexed: {updated.get('chunk_count')}")
    print(f"Chroma path: {settings.chroma_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the HDFC mutual fund corpus.")
    parser.add_argument("stage", choices=["load", "chunk", "embed", "index"])
    args = parser.parse_args(argv)

    settings = get_settings()
    logging.basicConfig(level=settings.app.log_level)

    return {
        "load": run_load,
        "chunk": run_chunk,
        "embed": run_embed,
        "index": run_index,
    }[args.stage]()


if __name__ == "__main__":
    raise SystemExit(main())
