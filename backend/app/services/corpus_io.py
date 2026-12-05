"""Read/write corpus artifacts (raw docs, chunks, embeddings) as UTF-8 JSON/JSONL."""

from __future__ import annotations

import json
from pathlib import Path

from backend.app.models.schemas import Chunk, RawDocument


def write_raw(path: Path, document: RawDocument) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(document.model_dump_json(indent=2), encoding="utf-8")
    tmp.replace(path)


def read_raw(path: Path) -> RawDocument:
    return RawDocument.model_validate(json.loads(path.read_text(encoding="utf-8")))


def write_chunks(path: Path, chunks: list[Chunk]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(chunk.model_dump_json() + "\n")
    tmp.replace(path)


def read_chunks(path: Path) -> list[Chunk]:
    if not path.exists():
        return []
    chunks: list[Chunk] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                chunks.append(Chunk.model_validate(json.loads(line)))
    return chunks


def write_embeddings(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    tmp.replace(path)


def read_embeddings(path: Path) -> dict[str, list[float]]:
    if not path.exists():
        return {}
    embeddings: dict[str, list[float]] = {}
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            embeddings[str(row["chunk_id"])] = list(row["embedding"])
    return embeddings
