from __future__ import annotations

import pytest

from backend.app.services.rag.retrieval import Retriever
from backend.app.services.vectorstore import LocalVectorStore
from backend.tests.support import KeywordEmbedder, embeddings_for, make_chunk


@pytest.fixture
def retriever(settings, registry):
    chunks = [
        make_chunk(
            registry,
            "hdfc-elss",
            "hdfc-elss:lock",
            "The lock-in period for HDFC ELSS Tax Saver Fund is 3 years.",
            fact_type="lock_in",
            section="Lock-in",
        ),
        make_chunk(
            registry,
            "hdfc-large-cap",
            "hdfc-large-cap:lock",
            "The lock-in period for HDFC Large Cap Fund is not applicable.",
            fact_type="lock_in",
            section="Lock-in",
        ),
        make_chunk(
            registry,
            "hdfc-elss",
            "hdfc-elss:exit",
            "The exit load for HDFC ELSS Tax Saver Fund is Nil.",
            fact_type="exit_load",
            section="Exit load",
        ),
        make_chunk(
            registry,
            "hdfc-large-cap",
            "hdfc-large-cap:exit",
            "The exit load for HDFC Large Cap Fund is 1% within one year.",
            fact_type="exit_load",
            section="Exit load",
        ),
        make_chunk(
            registry,
            "hdfc-large-cap",
            "hdfc-large-cap:expense",
            "The expense ratio of HDFC Large Cap Fund is 1%.",
            fact_type="expense_ratio",
            section="Expense ratio",
        ),
        make_chunk(
            registry,
            "amc-overview",
            "amc-overview:main",
            "HDFC Mutual Fund is an asset management company in India.",
            fact_type="amc_overview",
            section="AMC overview",
        ),
    ]
    embedder = KeywordEmbedder()
    store = LocalVectorStore(chunks, embeddings_for(embedder, chunks))
    return Retriever(
        settings=settings,
        registry=registry,
        store=store,
        embedder=embedder,
        manifest={"corpus_version": "test.1", "active_collection": None},
    )


def test_named_scheme_wins_similar_chunks(retriever):
    result = retriever.retrieve("What is the lock-in period for HDFC Large Cap Fund?")
    assert not result.no_context
    assert result.chunks[0].metadata.source_id == "hdfc-large-cap"
    assert result.citation.url.endswith("hdfc-large-cap-fund-direct-growth")


def test_follow_up_uses_active_scheme(retriever):
    result = retriever.retrieve("And its exit load?", active_scheme_id="hdfc-elss")
    assert result.chunks[0].metadata.source_id == "hdfc-elss"
    assert result.active_scheme_id == "hdfc-elss"


def test_ambiguous_scheme_returns_clarification_signal(retriever):
    result = retriever.retrieve("What is the expense ratio of HDFC fund?")
    assert result.ambiguous_schemes
    assert result.chunks == []


def test_irrelevant_question_returns_no_context_with_amc_citation(retriever):
    result = retriever.retrieve("What is the weather in Mumbai?")
    assert result.no_context
    assert result.chunks == []
    assert result.citation is not None
    assert result.citation.url.endswith("amc/hdfc-mutual-funds")


def test_missing_fact_type_becomes_no_answer(tmp_path, settings, registry):
    chunks = [
        make_chunk(
            registry,
            "amc-overview",
            "amc-overview:main",
            "HDFC Mutual Fund is an asset management company in India.",
            fact_type="amc_overview",
            section="AMC overview",
        )
    ]
    embedder = KeywordEmbedder()
    retriever = Retriever(
        settings=settings,
        registry=registry,
        store=LocalVectorStore(chunks, embeddings_for(embedder, chunks)),
        embedder=embedder,
        manifest={"corpus_version": "test.1"},
    )
    result = retriever.retrieve("How do I download a capital gains statement?")
    assert result.no_context
    assert result.citation.url.endswith("amc/hdfc-mutual-funds")
