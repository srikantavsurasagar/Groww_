"""Pydantic models shared across ingestion, retrieval, generation, and the API."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------
class Intent(str, Enum):
    PII = "PII"
    ADVISORY = "ADVISORY"
    PERFORMANCE = "PERFORMANCE"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    GREETING = "GREETING"
    FACTUAL = "FACTUAL"


class ResponseType(str, Enum):
    ANSWER = "answer"
    REFUSAL = "refusal"
    PRIVACY = "privacy"
    PERFORMANCE_REDIRECT = "performance_redirect"
    OUT_OF_SCOPE = "out_of_scope"
    NO_ANSWER = "no_answer"
    ERROR = "error"
    GREETING = "greeting"
    CLARIFICATION = "clarification"


FactType = Literal[
    "expense_ratio",
    "exit_load",
    "minimum_sip",
    "minimum_investment",
    "lock_in",
    "riskometer",
    "benchmark",
    "statements",
    "amc_overview",
    "other",
]


# ---------------------------------------------------------------------------
# Corpus / ingestion
# ---------------------------------------------------------------------------
class Section(BaseModel):
    model_config = ConfigDict(extra="ignore")

    heading: str
    text: str


class RawDocument(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source_id: str
    url: str
    title: str
    category: str
    scheme_name: str
    fetched_at: str
    content_hash: str
    text: str
    sections: list[Section]


class ChunkMetadata(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source_id: str
    source_url: str
    page_title: str
    scheme_name: str
    category: str
    section_heading: str
    fact_type: str
    chunk_index: int
    fetched_at: str
    corpus_version: str


class Chunk(BaseModel):
    model_config = ConfigDict(extra="ignore")

    chunk_id: str
    text: str
    metadata: ChunkMetadata


class IngestSourceReport(BaseModel):
    source_id: str
    url: str
    status: str  # ok | failed | skipped
    fetched_at: str | None = None
    content_hash: str | None = None
    sections: int = 0
    characters: int = 0
    error: str | None = None


class IngestReport(BaseModel):
    stage: str
    corpus_version: str | None = None
    sources: list[IngestSourceReport] = Field(default_factory=list)
    chunk_count: int | None = None


# ---------------------------------------------------------------------------
# Retrieval
# ---------------------------------------------------------------------------
class RetrievedChunk(BaseModel):
    model_config = ConfigDict(extra="ignore")

    chunk_id: str
    text: str
    metadata: ChunkMetadata
    cosine: float = 0.0
    final_score: float = 0.0


class Citation(BaseModel):
    title: str
    url: str
    scheme: str
    category: str


class RetrievalResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    query: str
    chunks: list[RetrievedChunk] = Field(default_factory=list)
    citation: Citation | None = None
    no_context: bool = False
    ambiguous_schemes: list[str] = Field(default_factory=list)
    active_scheme_id: str | None = None
    fact_type: str = "other"


# ---------------------------------------------------------------------------
# Guardrails
# ---------------------------------------------------------------------------
class PIIResult(BaseModel):
    has_pii: bool
    classes: list[str] = Field(default_factory=list)
    redacted_text: str


class IntentResult(BaseModel):
    intent: Intent
    scheme_id: str | None = None
    ambiguous_schemes: list[str] = Field(default_factory=list)
    confidence: float = 1.0


class GuardResult(BaseModel):
    response_type: ResponseType
    answer: str
    citation: Citation | None = None
    degraded: bool = False


# ---------------------------------------------------------------------------
# HTTP API
# ---------------------------------------------------------------------------
class ChatRequest(BaseModel):
    session_id: str | None = None
    message: str = Field(min_length=1, max_length=500)


class ChatResponse(BaseModel):
    session_id: str
    message_id: str
    type: ResponseType
    answer: str
    citation: Citation | None = None
    last_updated: str
    degraded: bool = False


class SourceOut(BaseModel):
    id: str
    title: str
    url: str
    category: str
    scheme_name: str


class ExamplesResponse(BaseModel):
    examples: list[str]


class HealthOut(BaseModel):
    status: str
    corpus_ready: bool
    corpus_version: str | None
    active_collection: str | None
    model: str
    embedding_backend: str | None = None
    vector_store: str | None = None


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorEnvelope(BaseModel):
    detail: ErrorDetail


# ---------------------------------------------------------------------------
# Messaging for the LLM provider
# ---------------------------------------------------------------------------
class Message(BaseModel):
    model_config = ConfigDict(extra="ignore")

    role: Literal["system", "user", "assistant"]
    content: str
