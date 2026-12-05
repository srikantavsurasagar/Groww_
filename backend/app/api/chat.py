"""Chat endpoints backed by the full RAG pipeline."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from backend.app.core.config import get_settings
from backend.app.core.errors import RateLimited
from backend.app.models.schemas import ChatRequest, ChatResponse
from backend.app.services.rag.pipeline import ChatPipeline
from backend.app.services.ratelimit import RateLimiter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["chat"])

_pipeline: ChatPipeline | None = None
_limiter: RateLimiter | None = None


def get_pipeline() -> ChatPipeline:
    global _pipeline
    if _pipeline is None:
        _pipeline = ChatPipeline()
    return _pipeline


def get_rate_limiter() -> RateLimiter:
    global _limiter
    if _limiter is None:
        _limiter = RateLimiter(get_settings().app.rate_limit_per_minute)
    return _limiter


def reset_singletons() -> None:
    """Test hook: drop cached pipeline/limiter after settings changes."""

    global _pipeline, _limiter
    _pipeline = None
    _limiter = None


class SessionResetRequest(BaseModel):
    session_id: str | None = None


@router.post("/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    request: Request,
    pipeline: ChatPipeline = Depends(get_pipeline),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> ChatResponse:
    key = body.session_id or (request.client.host if request.client else "anonymous")
    if not limiter.allow(key):
        raise RateLimited("Rate limit exceeded.")
    return await pipeline.handle(body.message, body.session_id)


@router.post("/session/reset")
async def reset_session(
    body: SessionResetRequest | None = None,
    pipeline: ChatPipeline = Depends(get_pipeline),
) -> dict[str, object]:
    session_id = body.session_id if body else None
    removed = pipeline.sessions.reset(session_id) if session_id else False
    return {"ok": True, "session_id": session_id, "removed": removed}
