"""Phase 0: the five-source allowlist and URL rejection."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from backend.app.core.errors import ConfigError, DisallowedSourceError
from backend.app.services.ingestion.sources import (
    EXPECTED_SOURCE_IDS,
    SourceConfig,
    SourceRegistry,
    assert_allowed_url,
    get_source,
    load_sources,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SOURCES_PATH = PROJECT_ROOT / "config" / "sources.yaml"


def test_loads_exactly_five_approved_sources():
    registry = load_sources(SOURCES_PATH)

    assert len(registry.sources) == 5
    assert registry.source_ids() == EXPECTED_SOURCE_IDS
    elss = registry.get_source("hdfc-elss")
    assert elss.url == (
        "https://groww.in/mutual-funds/"
        "hdfc-elss-tax-saver-fund-direct-plan-growth"
    )
    assert elss.category == "ELSS"


def test_assert_allowed_url_accepts_only_exact_allowlisted_urls():
    registry = load_sources(SOURCES_PATH)
    approved = registry.get_source("hdfc-large-cap").url

    assert registry.assert_allowed_url(approved) == approved

    rejected = [
        approved + "/",
        approved.replace("https://", "http://"),
        approved.replace("groww.in", "example.com"),
        "https://groww.in/mutual-funds/hdfc-extra-fund-direct-growth",
        "https://groww.in/mutual-funds/amc/hdfc-mutual-funds?ref=nav",
    ]
    for url in rejected:
        with pytest.raises(DisallowedSourceError):
            registry.assert_allowed_url(url)


def test_module_level_allowlist_uses_default_registry():
    approved = "https://groww.in/mutual-funds/amc/hdfc-mutual-funds"
    assert assert_allowed_url(approved) == approved
    assert get_source("amc-overview").category == "AMC"


def test_duplicate_ids_are_rejected():
    first = SourceConfig(
        id="fake-one",
        category="Test",
        scheme_name="Fake One",
        title="Fake One",
        url="https://groww.in/mutual-funds/fake-one",
    )
    duplicate_id = SourceConfig(
        id="fake-one",
        category="Test",
        scheme_name="Fake Two",
        title="Fake Two",
        url="https://groww.in/mutual-funds/fake-two",
    )

    with pytest.raises(ConfigError):
        SourceRegistry([first, duplicate_id])


def test_duplicate_urls_are_rejected():
    first = SourceConfig(
        id="fake-one",
        category="Test",
        scheme_name="Fake One",
        title="Fake One",
        url="https://groww.in/mutual-funds/fake-one",
    )
    duplicate_url = SourceConfig(
        id="fake-two",
        category="Test",
        scheme_name="Fake Two",
        title="Fake Two",
        url="https://groww.in/mutual-funds/fake-one",
    )

    with pytest.raises(ConfigError):
        SourceRegistry([first, duplicate_url])


def test_sixth_source_is_rejected_at_load_time(tmp_path):
    data = yaml.safe_load(SOURCES_PATH.read_text(encoding="utf-8"))
    extra = {
        "id": "hdfc-extra",
        "category": "Extra",
        "scheme_name": "HDFC Extra Fund Direct Growth",
        "title": "HDFC Extra Fund Direct Growth",
        "url": "https://groww.in/mutual-funds/hdfc-extra-fund-direct-growth",
    }
    data["sources"].append(extra)
    bad = tmp_path / "sources.yaml"
    bad.write_text(yaml.safe_dump(data), encoding="utf-8")

    with pytest.raises(ConfigError, match="exactly 5"):
        load_sources(bad)


def test_unknown_source_id_is_rejected():
    registry = load_sources(SOURCES_PATH)

    with pytest.raises(ConfigError):
        registry.get_source("does-not-exist")


def test_non_groww_or_insecure_urls_are_rejected_at_validation():
    bad_urls = [
        "http://groww.in/mutual-funds/fake",
        "https://example.com/mutual-funds/fake",
        "https://groww.in/some-other-page",
    ]
    for url in bad_urls:
        with pytest.raises(ValueError):
            SourceConfig(
                id="fake",
                category="Test",
                scheme_name="Fake",
                title="Fake",
                url=url,
            )
