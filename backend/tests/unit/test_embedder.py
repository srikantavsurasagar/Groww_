from __future__ import annotations

import math

from backend.app.services.ingestion.embedder import HashingEmbedder, cosine_similarity, validate_vector


def test_hash_embedder_dimension_and_norm():
    embedder = HashingEmbedder(384)
    vector = embedder.encode_one("HDFC ELSS lock-in period is three years")
    assert len(vector) == 384
    assert validate_vector(vector, 384)
    assert abs(math.sqrt(sum(value * value for value in vector)) - 1.0) < 1e-6


def test_hash_embedder_is_deterministic_and_similar_text_scores_higher():
    embedder = HashingEmbedder(384)
    a = embedder.encode_one("What is the expense ratio")
    b = embedder.encode_one("What is the expense ratio")
    c = embedder.encode_one("benchmark index for the scheme")
    assert a == b
    assert cosine_similarity(a, b) > cosine_similarity(a, c)


def test_validate_vector_rejects_bad_values():
    assert not validate_vector([0.0] * 383)
    assert not validate_vector([float("nan")] * 384)
    assert not validate_vector([2.0] * 384)
