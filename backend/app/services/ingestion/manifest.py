"""Corpus manifest helpers: atomic writes, versioning, and safe reads."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def utc_today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def read_manifest(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    """Write JSON to a sibling temp file, then atomically replace the target."""

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)


def next_corpus_version(existing: dict[str, Any] | None) -> str:
    """UTC date plus a revision suffix, bumped when a manifest already exists."""

    today = utc_today()
    if not existing:
        return f"{today}.1"
    current = str(existing.get("corpus_version") or "")
    if current.startswith(today + "."):
        try:
            revision = int(current.rsplit(".", 1)[1])
        except ValueError:
            revision = 0
        return f"{today}.{revision + 1}"
    return f"{today}.1"


def update_manifest(path: Path, **fields: Any) -> dict[str, Any]:
    manifest = read_manifest(path) or {}
    manifest.update(fields)
    write_json_atomic(path, manifest)
    return manifest


def last_updated_date(manifest: dict[str, Any] | None) -> str:
    """Date used for the 'Last updated from sources:' footer."""

    if not manifest:
        return utc_today()
    oldest = manifest.get("oldest_fetched_at")
    if isinstance(oldest, str) and oldest:
        return oldest[:10]
    built = manifest.get("built_at")
    if isinstance(built, str) and built:
        return built[:10]
    return utc_today()
