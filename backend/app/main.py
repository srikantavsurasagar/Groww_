"""FastAPI application entry point.

Phase 0 provides configuration validation, the source allowlist, redacting
logging, CORS for the local UI, the catalog endpoints, and a health check.
RAG stages are added in later phases.
"""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.api import admin, catalog, chat
from backend.app.core.config import get_settings
from backend.app.core.errors import AppError
from backend.app.core.logging import configure_logging, get_logger
from backend.app.models.schemas import ErrorDetail, ErrorEnvelope, HealthOut

logger = get_logger(__name__)

APP_VERSION = "0.1.0"
ALLOWED_UI_ORIGINS = [get_settings().app.frontend_origin]


def _read_manifest(path: Path) -> dict[str, object] | None:
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        logger.warning(
            "manifest_unreadable",
            extra={"event": "manifest_unreadable", "path": str(path)},
        )
        return None
    return data if isinstance(data, dict) else None


def _health_payload() -> HealthOut:
    settings = get_settings()
    manifest = _read_manifest(settings.manifest_path)

    corpus_version = None
    active_collection = None
    embedding_backend = None
    if manifest is not None:
        raw_version = manifest.get("corpus_version")
        raw_collection = manifest.get("active_collection")
        corpus_version = str(raw_version) if raw_version else None
        active_collection = str(raw_collection) if raw_collection else None
        raw_backend = manifest.get("embedding_backend")
        embedding_backend = str(raw_backend) if raw_backend else None

    has_local_store = settings.chunks_path.exists() and settings.embeddings_path.exists()
    has_chroma = settings.chroma_path.is_dir()
    corpus_ready = bool(manifest is not None and active_collection and (has_chroma or has_local_store))

    return HealthOut(
        status="ok" if corpus_ready else "setup",
        corpus_ready=corpus_ready,
        corpus_version=corpus_version,
        active_collection=active_collection,
        model=settings.generation.model,
        embedding_backend=embedding_backend,
        vector_store="chroma" if has_chroma else ("local" if has_local_store else None),
    )


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.app.log_level)
    logger.info(
        "app_start",
        extra={"event": "app_start", "env": settings.app.env, "model": settings.generation.model},
    )
    yield
    logger.info("app_stop", extra={"event": "app_stop"})


app = FastAPI(
    title="Groww Mutual Fund FAQ Assistant",
    description="Facts-only FAQ assistant for approved HDFC Mutual Fund pages.",
    version=APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_UI_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
    max_age=600,
)

app.include_router(chat.router)
app.include_router(catalog.router)
app.include_router(admin.router)


@app.exception_handler(AppError)
async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    logger.warning(
        "request_failed",
        extra={
            "event": "request_failed",
            "path": request.url.path,
            "http_status": exc.http_status,
            "error_code": exc.code,
        },
    )
    envelope = ErrorEnvelope(detail=ErrorDetail(code=exc.code, message=exc.public_message))
    return JSONResponse(status_code=exc.http_status, content=envelope.model_dump())


@app.exception_handler(RequestValidationError)
async def handle_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    _ = exc
    logger.info(
        "request_validation_failed",
        extra={
            "event": "request_validation_failed",
            "path": request.url.path,
            "http_status": 422,
            "error_code": "validation_error",
        },
    )
    envelope = ErrorEnvelope(
        detail=ErrorDetail(
            code="validation_error",
            message="Invalid request. Check the field lengths and try again.",
        )
    )
    return JSONResponse(status_code=422, content=envelope.model_dump())


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(
        "unhandled_error",
        extra={
            "event": "unhandled_error",
            "path": request.url.path,
            "http_status": 500,
            "error_code": "internal_error",
        },
    )
    _ = exc
    envelope = ErrorEnvelope(
        detail=ErrorDetail(
            code="internal_error",
            message="Something went wrong. Please try again.",
        )
    )
    return JSONResponse(status_code=500, content=envelope.model_dump())


@app.get("/", tags=["meta"])
async def root() -> dict[str, str]:
    return {
        "name": "Groww Mutual Fund FAQ Assistant",
        "version": APP_VERSION,
        "health": "/api/health",
        "docs": "/docs",
    }


@app.get("/api/health", response_model=HealthOut, tags=["meta"])
async def health() -> HealthOut:
    return _health_payload()
