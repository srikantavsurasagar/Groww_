from __future__ import annotations

import httpx
import pytest

from backend.app.core.errors import DisallowedSourceError
from backend.app.services.ingestion.loader import fetch_source


def test_disallowed_url_is_rejected_before_network(settings, registry):
    source = registry.get_source("hdfc-elss")
    bad_source = source.model_copy(update={"url": "https://groww.in/mutual-funds/evil-fund"})
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, headers={"content-type": "text/html"}, text="<html></html>")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(DisallowedSourceError):
        fetch_source(bad_source, settings, registry, client)
    assert calls == []


def test_redirect_is_rejected(settings, registry):
    source = registry.get_source("hdfc-elss")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "https://evil.example/path"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    outcome = fetch_source(source, settings, registry, client)
    assert outcome.html is None
    assert outcome.error and outcome.error.startswith("redirect_rejected")


def test_non_html_content_type_is_rejected(settings, registry):
    source = registry.get_source("hdfc-elss")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "application/json"}, text="{}")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    outcome = fetch_source(source, settings, registry, client)
    assert outcome.html is None
    assert outcome.error and outcome.error.startswith("unexpected_content_type")


def test_successful_fetch_is_cached_to_disk(settings, registry):
    source = registry.get_source("hdfc-elss")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/html"}, text="<html>ok</html>")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    outcome = fetch_source(source, settings, registry, client)
    assert outcome.html == "<html>ok</html>"
    cached = settings.html_dir / "hdfc-elss.html"
    assert cached.exists()
    assert cached.read_text(encoding="utf-8") == "<html>ok</html>"
