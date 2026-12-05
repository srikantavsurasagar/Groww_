from __future__ import annotations

import json

import httpx
import respx

from backend.app.cli import ingest as ingest_cli


@respx.mock
def test_load_builds_five_documents_and_manifest(monkeypatch, settings, registry, fixture_html):
    for source in registry.sources:
        respx.get(source.url).mock(
            return_value=httpx.Response(
                200,
                headers={"content-type": "text/html; charset=utf-8"},
                text=fixture_html(source.id),
            )
        )

    monkeypatch.setattr(ingest_cli, "get_settings", lambda: settings)
    code = ingest_cli.run_load()
    assert code == 0

    raw_files = sorted(settings.raw_dir.glob("*.json"))
    assert [path.stem for path in raw_files] == sorted(source.id for source in registry.sources)

    manifest = json.loads(settings.manifest_path.read_text(encoding="utf-8"))
    assert manifest["corpus_version"]
    assert manifest["chunk_count"] == 0
    assert {entry["source_id"] for entry in manifest["sources"]} == {
        source.id for source in registry.sources
    }
    for entry in manifest["sources"]:
        assert entry["content_hash"].startswith("sha256:")
        assert entry["fetched_at"].endswith("Z")


@respx.mock
def test_failed_source_keeps_previous_document(monkeypatch, settings, registry, fixture_html):
    for source in registry.sources:
        respx.get(source.url).mock(
            return_value=httpx.Response(
                200,
                headers={"content-type": "text/html; charset=utf-8"},
                text=fixture_html(source.id),
            )
        )
    monkeypatch.setattr(ingest_cli, "get_settings", lambda: settings)
    assert ingest_cli.run_load() == 0
    previous = (settings.raw_dir / "hdfc-elss.json").read_text(encoding="utf-8")

    # Second refresh: ELSS now redirects; the other four still work.
    respx.get(registry.get_source("hdfc-elss").url).mock(
        return_value=httpx.Response(302, headers={"location": "https://evil.example/"})
    )
    assert ingest_cli.run_load() == 0
    assert (settings.raw_dir / "hdfc-elss.json").read_text(encoding="utf-8") == previous
