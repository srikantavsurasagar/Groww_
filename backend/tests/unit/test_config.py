"""Phase 0: settings precedence and validation."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from backend.app.core.config import (
    PROJECT_ROOT,
    clear_settings_cache,
    get_settings,
    load_settings,
)

_ENV_KEYS = (
    "APP_ENV",
    "MAX_MESSAGE_CHARS",
    "SESSION_TTL_MINUTES",
    "RATE_LIMIT_PER_MINUTE",
    "LOG_LEVEL",
    "INGEST_TIMEOUT_SECONDS",
    "MIN_CONTENT_CHARS",
    "MAX_CHUNK_TOKENS",
    "MIN_CHUNK_TOKENS",
    "OVERLAP_TOKENS",
    "KEEP_TABLES_INTACT",
    "EMBEDDING_MODEL",
    "EMBEDDING_BATCH_SIZE",
    "TOP_K_QUERY",
    "TOP_K_CONTEXT",
    "MIN_SCORE",
    "SCHEME_BOOST",
    "FACT_TYPE_BOOST",
    "LEXICAL_BOOST",
    "LLM_MODEL",
    "LLM_TEMPERATURE",
    "LLM_MAX_TOKENS",
    "LLM_TIMEOUT_SECONDS",
    "CHROMA_PATH",
    "GROQ_API_KEY",
    "CONFIG_PATH",
    "SOURCES_PATH",
)


def _clear_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in _ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def _write_yaml(path: Path, data: dict) -> Path:
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def test_defaults_when_config_file_is_missing(tmp_path, monkeypatch):
    _clear_env(monkeypatch)

    settings = load_settings(config_path=tmp_path / "missing.yaml", env_file=None)

    assert settings.app.max_message_chars == 500
    assert settings.chunking.max_chunk_tokens == 800
    assert settings.chunking.min_chunk_tokens == 80
    assert settings.retrieval.top_k_query == 8
    assert settings.retrieval.top_k_context == 5
    assert settings.generation.model == "qwen/qwen3.8-27b"
    assert settings.chroma_path == PROJECT_ROOT / "corpus" / "chroma"


def test_yaml_overrides_defaults(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    config = _write_yaml(
        tmp_path / "settings.yaml",
        {
            "app": {"max_message_chars": 321},
            "chunking": {"max_chunk_tokens": 500, "min_chunk_tokens": 60},
            "retrieval": {"top_k_context": 2},
        },
    )

    settings = load_settings(config_path=config, env_file=None)

    assert settings.app.max_message_chars == 321
    assert settings.chunking.max_chunk_tokens == 500
    assert settings.retrieval.top_k_context == 2
    # Untouched values keep their defaults.
    assert settings.app.session_ttl_minutes == 30


def test_environment_overrides_yaml(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    config = _write_yaml(
        tmp_path / "settings.yaml",
        {"app": {"max_message_chars": 321}, "retrieval": {"top_k_context": 2}},
    )
    monkeypatch.setenv("MAX_MESSAGE_CHARS", "777")
    monkeypatch.setenv("TOP_K_CONTEXT", "3")
    monkeypatch.setenv("KEEP_TABLES_INTACT", "false")

    settings = load_settings(config_path=config, env_file=None)

    assert settings.app.max_message_chars == 777
    assert settings.retrieval.top_k_context == 3
    assert settings.chunking.keep_tables_intact is False


def test_get_settings_is_cached(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    monkeypatch.setenv("CONFIG_PATH", str(tmp_path / "missing.yaml"))
    clear_settings_cache()

    first = get_settings()
    second = get_settings()

    assert first is second


def test_invalid_chunk_bounds_raise(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    config = _write_yaml(
        tmp_path / "settings.yaml",
        {"chunking": {"min_chunk_tokens": 900, "max_chunk_tokens": 800}},
    )

    with pytest.raises(ValidationError):
        load_settings(config_path=config, env_file=None)


def test_top_k_context_must_not_exceed_query(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    config = _write_yaml(
        tmp_path / "settings.yaml",
        {"retrieval": {"top_k_query": 3, "top_k_context": 5}},
    )

    with pytest.raises(ValidationError):
        load_settings(config_path=config, env_file=None)


def test_relative_chroma_path_is_resolved_from_project_root(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    config = _write_yaml(
        tmp_path / "settings.yaml", {"chroma_path": "./custom/chroma"}
    )

    settings = load_settings(config_path=config, env_file=None)

    assert settings.chroma_path == PROJECT_ROOT / "custom" / "chroma"


def test_groq_key_is_secret_and_not_in_repr(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_do_not_log_1234567890")

    settings = load_settings(config_path=tmp_path / "missing.yaml", env_file=None)

    assert settings.groq_api_key is not None
    assert settings.groq_api_key.get_secret_value() == "gsk_test_do_not_log_1234567890"
    assert "gsk_test_do_not_log" not in repr(settings)
