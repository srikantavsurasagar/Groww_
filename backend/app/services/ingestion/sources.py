"""Approved source registry and allowlist enforcement.

The five sources in ``config/sources.yaml`` are the only pages this project may
fetch, index, or cite. The loader in later phases must call
``assert_allowed_url`` *before* making a network request.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.core.config import PROJECT_ROOT
from backend.app.core.errors import ConfigError, DisallowedSourceError

DEFAULT_SOURCES_PATH = PROJECT_ROOT / "config" / "sources.yaml"

EXPECTED_SOURCE_IDS = frozenset(
    {
        "amc-overview",
        "hdfc-large-cap",
        "hdfc-flexi-cap",
        "hdfc-elss",
        "hdfc-mid-cap",
    }
)


class SourceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    category: str = Field(min_length=1)
    scheme_name: str = Field(min_length=1)
    title: str = Field(min_length=1)
    url: str = Field(min_length=1)

    @field_validator("url")
    @classmethod
    def _validate_url(cls, value: str) -> str:
        parsed = urlparse(value)
        if parsed.scheme != "https":
            raise ValueError("source URLs must use https")
        if parsed.netloc != "groww.in":
            raise ValueError("source URLs must be on groww.in")
        if not parsed.path.startswith("/mutual-funds/"):
            raise ValueError("source URLs must be mutual-fund pages")
        if parsed.query or parsed.fragment:
            raise ValueError("source URLs must not contain query strings or fragments")
        return value


class SourceRegistry:
    """Immutable, validated view of the approved corpus."""

    def __init__(self, sources: list[SourceConfig]) -> None:
        if not sources:
            raise ConfigError("At least one approved source is required.")

        ids = [source.id for source in sources]
        urls = [source.url for source in sources]
        if len(set(ids)) != len(ids):
            raise ConfigError("Duplicate source IDs in the allowlist.")
        if len(set(urls)) != len(urls):
            raise ConfigError("Duplicate source URLs in the allowlist.")

        self._sources = tuple(sources)
        self._by_id = {source.id: source for source in sources}
        self._urls = frozenset(urls)

    @property
    def sources(self) -> tuple[SourceConfig, ...]:
        return self._sources

    def get_source(self, source_id: str) -> SourceConfig:
        try:
            return self._by_id[source_id]
        except KeyError as exc:
            raise ConfigError(f"Unknown source ID: {source_id}") from exc

    def assert_allowed_url(self, url: str) -> str:
        if url not in self._urls:
            raise DisallowedSourceError(
                "URL is not in the approved source allowlist."
            )
        return url

    def allowed_urls(self) -> frozenset[str]:
        return self._urls

    def source_ids(self) -> frozenset[str]:
        return frozenset(self._by_id)


def load_sources(path: Path | str | None = None) -> SourceRegistry:
    """Load and validate the approved source allowlist (exactly five pages)."""

    if path is None:
        configured = os.getenv("SOURCES_PATH", "").strip()
        path = Path(configured) if configured else DEFAULT_SOURCES_PATH

    resolved = Path(path)
    if not resolved.is_absolute():
        resolved = PROJECT_ROOT / resolved

    if not resolved.exists():
        raise ConfigError(f"Sources file not found: {resolved}")

    with resolved.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ConfigError("Sources file must contain a mapping.")

    raw_sources = data.get("sources")
    if not isinstance(raw_sources, list):
        raise ConfigError("Sources file must contain a 'sources' list.")

    try:
        sources = [SourceConfig.model_validate(item) for item in raw_sources]
    except Exception as exc:  # pydantic ValidationError -> ConfigError
        raise ConfigError("Sources file contains an invalid source entry.") from exc

    if len(sources) != 5:
        raise ConfigError(
            f"Expected exactly 5 approved sources, found {len(sources)}."
        )

    found_ids = {source.id for source in sources}
    if found_ids != EXPECTED_SOURCE_IDS:
        missing = sorted(EXPECTED_SOURCE_IDS - found_ids)
        unexpected = sorted(found_ids - EXPECTED_SOURCE_IDS)
        raise ConfigError(
            f"Source IDs do not match the approved set. Missing={missing}, "
            f"unexpected={unexpected}."
        )

    return SourceRegistry(sources)


@lru_cache(maxsize=1)
def get_registry() -> SourceRegistry:
    return load_sources()


def assert_allowed_url(url: str) -> str:
    """Reject any URL that is not one of the five approved pages."""

    return get_registry().assert_allowed_url(url)


def get_source(source_id: str) -> SourceConfig:
    return get_registry().get_source(source_id)


def clear_registry_cache() -> None:
    get_registry.cache_clear()
