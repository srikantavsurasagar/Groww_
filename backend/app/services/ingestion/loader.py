"""RAG Stage 1a — allowlist-only page fetching.

The loader iterates *only* ``config/sources.yaml``. It rejects any URL that is
not one of the five approved pages *before* a request is made, does not follow
redirects, and never parses or enqueues links discovered in the HTML.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import httpx

from backend.app.core.config import Settings
from backend.app.services.ingestion.manifest import utc_now_iso
from backend.app.services.ingestion.sources import SourceConfig, SourceRegistry


@dataclass
class FetchOutcome:
    source: SourceConfig
    html: str | None
    fetched_at: str | None
    error: str | None = None
    status_code: int | None = None


def _write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def fetch_source(
    source: SourceConfig,
    settings: Settings,
    registry: SourceRegistry,
    client: httpx.Client,
) -> FetchOutcome:
    """Fetch one approved source. Any disallowed URL raises before network I/O."""

    registry.assert_allowed_url(source.url)

    headers = {"User-Agent": settings.ingest.user_agent, "Accept": "text/html"}
    try:
        response = client.get(source.url, headers=headers, follow_redirects=False)
    except httpx.HTTPError as exc:
        return FetchOutcome(source=source, html=None, fetched_at=None, error=f"http_error: {type(exc).__name__}")

    if 300 <= response.status_code < 400:
        location = response.headers.get("location", "unknown")
        return FetchOutcome(
            source=source,
            html=None,
            fetched_at=None,
            error=f"redirect_rejected: {location}",
            status_code=response.status_code,
        )

    if response.status_code != 200:
        return FetchOutcome(
            source=source,
            html=None,
            fetched_at=None,
            error=f"http_status: {response.status_code}",
            status_code=response.status_code,
        )

    content_type = response.headers.get("content-type", "")
    if "html" not in content_type.lower():
        return FetchOutcome(
            source=source,
            html=None,
            fetched_at=None,
            error=f"unexpected_content_type: {content_type or 'unknown'}",
            status_code=response.status_code,
        )

    html = response.text
    _write_text_atomic(settings.html_dir / f"{source.id}.html", html)
    return FetchOutcome(
        source=source,
        html=html,
        fetched_at=utc_now_iso(),
        status_code=response.status_code,
    )


def fetch_all(
    settings: Settings,
    registry: SourceRegistry,
    client: httpx.Client | None = None,
) -> list[FetchOutcome]:
    """Fetch exactly the sources in the allowlist, one request each."""

    owns_client = client is None
    if client is None:
        client = httpx.Client(timeout=settings.ingest.timeout_seconds)

    try:
        return [fetch_source(source, settings, registry, client) for source in registry.sources]
    finally:
        if owns_client:
            client.close()
