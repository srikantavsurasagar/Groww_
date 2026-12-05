"""Local-only admin/debug endpoints."""

from __future__ import annotations

import asyncio
import threading

from fastapi import APIRouter, HTTPException

from backend.app.core.config import get_settings
from backend.app.core.errors import Forbidden
from backend.app.services.rag.retrieval import debug_store

router = APIRouter(prefix="/api", tags=["admin"])

_ingest_lock = threading.Lock()


def _require_local() -> None:
    if get_settings().app.env != "local":
        raise Forbidden("Admin/debug endpoints are disabled outside local mode.")


@router.post("/admin/ingest")
async def trigger_ingest() -> dict[str, object]:
    """Run the full corpus refresh (local demo only, one at a time)."""

    _require_local()
    if not _ingest_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="An ingest is already running.")
    try:
        from backend.app.cli import ingest as ingest_cli

        def _run() -> dict[str, object]:
            results: dict[str, object] = {}
            for stage, runner in (
                ("load", ingest_cli.run_load),
                ("chunk", ingest_cli.run_chunk),
                ("embed", ingest_cli.run_embed),
                ("index", ingest_cli.run_index),
            ):
                code = runner()
                results[stage] = "ok" if code == 0 else "failed"
                if code != 0:
                    break
            return results

        return await asyncio.to_thread(_run)
    finally:
        _ingest_lock.release()


@router.get("/debug/last-retrieval")
async def last_retrieval(session_id: str) -> dict[str, object]:
    _require_local()
    result = debug_store.get(session_id)
    if result is None:
        raise HTTPException(status_code=404, detail="No retrieval recorded for that session.")
    return result.model_dump()
