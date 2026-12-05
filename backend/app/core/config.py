"""Application configuration.

Precedence (highest wins):
    1. Environment variables (including values loaded from ``.env``)
    2. ``config/settings.yaml``
    3. Model defaults defined here

``get_settings()`` is cached for the process; tests should call
``clear_settings_cache()`` when they change the environment or config file.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "settings.yaml"
DEFAULT_SOURCES_PATH = PROJECT_ROOT / "config" / "sources.yaml"
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env"

_BaseModel = BaseModel


def _bool(value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"Invalid boolean value: {value!r}")


def _deep_merge(target: dict[str, Any], source: dict[str, Any]) -> dict[str, Any]:
    for key, value in source.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _deep_merge(target[key], value)
        else:
            target[key] = value
    return target


def _set_nested(target: dict[str, Any], path: tuple[str, ...], value: Any) -> None:
    cursor = target
    for key in path[:-1]:
        node = cursor.get(key)
        if not isinstance(node, dict):
            node = {}
            cursor[key] = node
        cursor = node
    cursor[path[-1]] = value


class AppSettings(_BaseModel):
    model_config = ConfigDict(extra="ignore")

    env: str = "local"
    max_message_chars: int = Field(default=500, ge=1, le=10_000)
    session_ttl_minutes: int = Field(default=30, ge=1)
    rate_limit_per_minute: int = Field(default=20, ge=1)
    log_level: str = "INFO"
    frontend_origin: str = "http://localhost:5173"


class IngestSettings(_BaseModel):
    model_config = ConfigDict(extra="ignore")

    timeout_seconds: float = Field(default=20.0, gt=0, le=120)
    min_content_chars: int = Field(default=1500, ge=1)
    user_agent: str = "GrowAppRAGDemo/0.1 (local demo)"
    fetch_mode: str = "http"  # http | browser (render-only fallback)


class ChunkingSettings(_BaseModel):
    model_config = ConfigDict(extra="ignore")

    max_chunk_tokens: int = Field(default=800, ge=50)
    min_chunk_tokens: int = Field(default=80, ge=1)
    overlap_tokens: int = Field(default=100, ge=0)
    keep_tables_intact: bool = True

    @model_validator(mode="after")
    def _validate_bounds(self) -> "ChunkingSettings":
        if self.min_chunk_tokens >= self.max_chunk_tokens:
            raise ValueError("min_chunk_tokens must be smaller than max_chunk_tokens")
        if self.overlap_tokens >= self.max_chunk_tokens:
            raise ValueError("overlap_tokens must be smaller than max_chunk_tokens")
        return self


class EmbeddingSettings(_BaseModel):
    model_config = ConfigDict(extra="ignore")

    model: str = "all-MiniLM-L6-v2"
    batch_size: int = Field(default=64, ge=1, le=512)
    # auto: use sentence-transformers when importable, else deterministic hash.
    backend: str = "auto"  # auto | sentence-transformers | hash
    dim: int = Field(default=384, ge=8)
    device: str = "cpu"


class RetrievalSettings(_BaseModel):
    model_config = ConfigDict(extra="ignore")

    top_k_query: int = Field(default=8, ge=1, le=50)
    top_k_context: int = Field(default=5, ge=1, le=50)
    min_score: float = Field(default=0.25, ge=0.0, le=2.0)
    min_cosine: float = Field(default=0.35, ge=0.0, le=1.0)
    scheme_boost: float = Field(default=0.15, ge=0.0)
    fact_type_boost: float = Field(default=0.10, ge=0.0)
    lexical_boost: float = Field(default=0.05, ge=0.0)
    vector_store: str = "auto"  # auto | chroma | local

    @model_validator(mode="after")
    def _validate_top_k(self) -> "RetrievalSettings":
        if self.top_k_context > self.top_k_query:
            raise ValueError("top_k_context must not exceed top_k_query")
        return self


class GenerationSettings(_BaseModel):
    model_config = ConfigDict(extra="ignore")

    model: str = "qwen/qwen3.8-27b"
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    max_tokens: int = Field(default=220, ge=1, le=4096)
    timeout_seconds: float = Field(default=12.0, gt=0, le=120)
    provider: str = "auto"  # auto | groq | extractive
    max_context_chars: int = Field(default=6000, ge=500)


class Settings(BaseSettings):
    """Fully resolved runtime settings."""

    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    project_root: Path = PROJECT_ROOT
    config_path: Path = DEFAULT_CONFIG_PATH
    sources_path: Path = DEFAULT_SOURCES_PATH
    corpus_dir: Path = PROJECT_ROOT / "corpus"
    chroma_path: Path = PROJECT_ROOT / "corpus" / "chroma"

    app: AppSettings = Field(default_factory=AppSettings)
    ingest: IngestSettings = Field(default_factory=IngestSettings)
    chunking: ChunkingSettings = Field(default_factory=ChunkingSettings)
    embedding: EmbeddingSettings = Field(default_factory=EmbeddingSettings)
    retrieval: RetrievalSettings = Field(default_factory=RetrievalSettings)
    generation: GenerationSettings = Field(default_factory=GenerationSettings)

    groq_api_key: SecretStr | None = Field(default=None, repr=False)

    @model_validator(mode="after")
    def _resolve_paths(self) -> "Settings":
        if not self.project_root.is_absolute():
            self.project_root = PROJECT_ROOT / self.project_root
        for name in ("corpus_dir", "chroma_path", "config_path", "sources_path"):
            value = getattr(self, name)
            if not value.is_absolute():
                setattr(self, name, self.project_root / value)
        return self

    # ---- Derived corpus paths -------------------------------------------
    @property
    def raw_dir(self) -> Path:
        return self.corpus_dir / "raw"

    @property
    def html_dir(self) -> Path:
        return self.raw_dir / "_html"

    @property
    def chunks_path(self) -> Path:
        return self.corpus_dir / "chunks.jsonl"

    @property
    def embeddings_path(self) -> Path:
        return self.corpus_dir / "embeddings.jsonl"

    @property
    def manifest_path(self) -> Path:
        return self.corpus_dir / "manifest.json"


# Environment variable -> nested settings path + parser.
_ENV_MAP: dict[str, tuple[tuple[str, ...], Any]] = {
    "APP_ENV": (("app", "env"), str),
    "MAX_MESSAGE_CHARS": (("app", "max_message_chars"), int),
    "SESSION_TTL_MINUTES": (("app", "session_ttl_minutes"), int),
    "RATE_LIMIT_PER_MINUTE": (("app", "rate_limit_per_minute"), int),
    "LOG_LEVEL": (("app", "log_level"), str),
    "FRONTEND_ORIGIN": (("app", "frontend_origin"), str),
    "INGEST_TIMEOUT_SECONDS": (("ingest", "timeout_seconds"), float),
    "MIN_CONTENT_CHARS": (("ingest", "min_content_chars"), int),
    "FETCH_MODE": (("ingest", "fetch_mode"), str),
    "MAX_CHUNK_TOKENS": (("chunking", "max_chunk_tokens"), int),
    "MIN_CHUNK_TOKENS": (("chunking", "min_chunk_tokens"), int),
    "OVERLAP_TOKENS": (("chunking", "overlap_tokens"), int),
    "KEEP_TABLES_INTACT": (("chunking", "keep_tables_intact"), _bool),
    "EMBEDDING_MODEL": (("embedding", "model"), str),
    "EMBEDDING_BATCH_SIZE": (("embedding", "batch_size"), int),
    "EMBEDDING_BACKEND": (("embedding", "backend"), str),
    "EMBEDDING_DIM": (("embedding", "dim"), int),
    "TOP_K_QUERY": (("retrieval", "top_k_query"), int),
    "TOP_K_CONTEXT": (("retrieval", "top_k_context"), int),
    "MIN_SCORE": (("retrieval", "min_score"), float),
    "MIN_COSINE": (("retrieval", "min_cosine"), float),
    "SCHEME_BOOST": (("retrieval", "scheme_boost"), float),
    "FACT_TYPE_BOOST": (("retrieval", "fact_type_boost"), float),
    "LEXICAL_BOOST": (("retrieval", "lexical_boost"), float),
    "VECTOR_STORE": (("retrieval", "vector_store"), str),
    "LLM_MODEL": (("generation", "model"), str),
    "LLM_TEMPERATURE": (("generation", "temperature"), float),
    "LLM_MAX_TOKENS": (("generation", "max_tokens"), int),
    "LLM_TIMEOUT_SECONDS": (("generation", "timeout_seconds"), float),
    "LLM_PROVIDER": (("generation", "provider"), str),
    "MAX_CONTEXT_CHARS": (("generation", "max_context_chars"), int),
    "CHROMA_PATH": (("chroma_path",), str),
    "CORPUS_DIR": (("corpus_dir",), str),
    "SOURCES_PATH": (("sources_path",), str),
    "GROQ_API_KEY": (("groq_api_key",), str),
}


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Settings file must contain a mapping: {path}")
    return data


def load_settings(
    config_path: Path | str | None = None,
    env_file: Path | str | None = DEFAULT_ENV_FILE,
) -> Settings:
    """Load settings with env > YAML > defaults precedence."""

    if env_file is not None:
        load_dotenv(dotenv_path=Path(env_file), override=False)

    if config_path is None:
        config_path = os.getenv("CONFIG_PATH", "").strip() or DEFAULT_CONFIG_PATH
    resolved_config = Path(config_path)
    if not resolved_config.is_absolute():
        resolved_config = PROJECT_ROOT / resolved_config

    data = _read_yaml(resolved_config)
    overrides: dict[str, Any] = {}
    for env_name, (path, parser) in _ENV_MAP.items():
        raw = os.getenv(env_name)
        if raw is None or raw.strip() == "":
            continue
        _set_nested(overrides, path, parser(raw))

    merged = _deep_merge(data, overrides)
    merged["project_root"] = str(PROJECT_ROOT)
    merged["config_path"] = str(resolved_config)

    return Settings.model_validate(merged)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()


def clear_settings_cache() -> None:
    get_settings.cache_clear()
