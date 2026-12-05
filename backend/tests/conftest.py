"""Shared pytest fixtures and repository import setup."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.core.config import clear_settings_cache
from backend.app.services.ingestion.sources import clear_registry_cache, get_registry

from backend.tests.support import FIXTURES, make_settings


@pytest.fixture(autouse=True)
def _clear_process_caches():
    """Keep cached settings/registry from leaking between tests."""

    clear_settings_cache()
    clear_registry_cache()
    yield
    clear_settings_cache()
    clear_registry_cache()


@pytest.fixture
def registry():
    return get_registry()


@pytest.fixture
def settings(tmp_path):
    return make_settings(tmp_path)


@pytest.fixture
def fixture_html():
    def _load(name: str) -> str:
        return (FIXTURES / f"{name}.html").read_text(encoding="utf-8")

    return _load
