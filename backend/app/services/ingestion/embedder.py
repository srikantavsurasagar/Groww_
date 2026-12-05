"""RAG Stage 3a — embeddings.

Primary backend: ``all-MiniLM-L6-v2`` via sentence-transformers (384-dim,
L2-normalized). If the heavy dependency or model is unavailable, a deterministic
384-dim feature-hashing embedder keeps the pipeline runnable offline. Both
produce L2-normalized vectors, so cosine similarity is a dot product.
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
from typing import Protocol, Sequence

from backend.app.core.config import Settings

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


class Embedder(Protocol):
    name: str
    dim: int

    def encode(self, texts: Sequence[str]) -> list[list[float]]: ...

    def encode_one(self, text: str) -> list[float]: ...


def _features(text: str) -> list[str]:
    tokens = _TOKEN_RE.findall(text.lower())
    features = list(tokens)
    features.extend(f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1))
    return features or ["<empty>"]


def _stable_hash(value: str) -> int:
    return int.from_bytes(hashlib.blake2b(value.encode("utf-8"), digest_size=8).digest(), "big")


class HashingEmbedder:
    """Deterministic signed feature-hashing embedder (offline fallback)."""

    def __init__(self, dim: int = 384) -> None:
        self.dim = int(dim)
        self.name = f"hash-fallback-{self.dim}"

    def encode_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dim
        for feature in _features(text):
            hashed = _stable_hash(feature)
            index = hashed % self.dim
            sign = 1.0 if (hashed >> 63) & 1 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector))
        if norm > 0:
            vector = [value / norm for value in vector]
        return vector

    def encode(self, texts: Sequence[str]) -> list[list[float]]:
        return [self.encode_one(text) for text in texts]


class SentenceTransformerEmbedder:
    """all-MiniLM-L6-v2 via sentence-transformers."""

    def __init__(self, model_name: str, batch_size: int, device: str = "cpu") -> None:
        from sentence_transformers import SentenceTransformer  # heavy, lazy import

        self._batch_size = batch_size
        self._model = SentenceTransformer(model_name, device=device)
        self._model.encode(["warmup"], normalize_embeddings=True, show_progress_bar=False)
        self.name = model_name
        self.dim = int(self._model.get_sentence_embedding_dimension())

    def encode(self, texts: Sequence[str]) -> list[list[float]]:
        matrix = self._model.encode(
            list(texts),
            batch_size=self._batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return [[float(value) for value in row] for row in matrix]

    def encode_one(self, text: str) -> list[float]:
        return self.encode([text])[0]


def get_embedder(settings: Settings, backend: str | None = None) -> Embedder:
    chosen = (backend or settings.embedding.backend or "auto").lower()
    if chosen in {"sentence-transformers", "sentence_transformers", "auto"}:
        try:
            embedder = SentenceTransformerEmbedder(
                settings.embedding.model, settings.embedding.batch_size, settings.embedding.device
            )
            logger.info(
                "embedder_loaded",
                extra={"event": "embedder_loaded", "model": embedder.name},
            )
            return embedder
        except Exception as exc:  # noqa: BLE001 - fallback is intentional
            if chosen != "auto":
                logger.warning(
                    "embedder_fallback",
                    extra={"event": "embedder_fallback", "error_code": type(exc).__name__},
                )
            else:
                logger.info(
                    "embedder_fallback",
                    extra={"event": "embedder_fallback", "error_code": type(exc).__name__},
                )
    return HashingEmbedder(settings.embedding.dim)


def validate_vector(vector: Sequence[float], expected_dim: int = 384, tolerance: float = 1e-3) -> bool:
    if len(vector) != expected_dim:
        return False
    if not all(math.isfinite(value) for value in vector):
        return False
    norm = math.sqrt(sum(value * value for value in vector))
    return abs(norm - 1.0) <= tolerance
