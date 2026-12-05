"""End-to-end pipeline tests: PII -> intent -> retrieval -> generation -> guard.

Offline and deterministic: the LLM is a stub and retrieval uses a local vector
store with a keyword embedder.
"""

from __future__ import annotations

import pytest

from backend.app.core.errors import LLMTimeout, LLMUnavailable
from backend.app.models.schemas import ResponseType
from backend.app.services.ingestion.manifest import write_json_atomic
from backend.app.services.rag.pipeline import ChatPipeline
from backend.app.services.rag.prompt import build_user_prompt
from backend.app.services.rag.retrieval import Retriever
from backend.app.services.session import SessionStore
from backend.app.services.vectorstore import LocalVectorStore
from backend.tests.support import KeywordEmbedder, embeddings_for, make_chunk


class FakeProvider:
    name = "fake-provider"

    def __init__(self, reply: str | Exception = "The exit load is Nil.") -> None:
        self.reply = reply
        self.calls: list[list] = []

    async def complete(self, messages, *, temperature: float, max_tokens: int) -> str:
        self.calls.append(messages)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def _chunks(registry):
    return [
        make_chunk(
            registry,
            "hdfc-elss",
            "elss:lock",
            "HDFC ELSS Tax Saver Fund — Lock-in: The lock-in period is 3 years from the date of investment.",
            fact_type="lock_in",
            section="Lock-in",
        ),
        make_chunk(
            registry,
            "hdfc-elss",
            "elss:exit",
            "HDFC ELSS Tax Saver Fund — Exit load: The exit load is Nil.",
            fact_type="exit_load",
            section="Exit load",
        ),
        make_chunk(
            registry,
            "hdfc-large-cap",
            "large:expense",
            "HDFC Large Cap Fund — Expense ratio: The expense ratio is 1% inclusive of GST.",
            fact_type="expense_ratio",
            section="Expense ratio",
        ),
        make_chunk(
            registry,
            "hdfc-mid-cap",
            "mid:sip",
            "HDFC Mid Cap Fund — Minimum investment: The minimum SIP investment is ₹100.",
            fact_type="minimum_sip",
            section="Minimum investment",
        ),
        make_chunk(
            registry,
            "amc-overview",
            "amc:main",
            "HDFC Mutual Fund — AMC overview: HDFC Mutual Fund is an asset management company in India.",
            fact_type="amc_overview",
            section="AMC overview",
        ),
    ]


@pytest.fixture
def retriever(settings, registry):
    chunks = _chunks(registry)
    embedder = KeywordEmbedder()
    return Retriever(
        settings=settings,
        registry=registry,
        store=LocalVectorStore(chunks, embeddings_for(embedder, chunks)),
        embedder=embedder,
        manifest={"corpus_version": "test.1"},
    )


def _pipeline(settings, registry, retriever, provider) -> ChatPipeline:
    write_json_atomic(
        settings.manifest_path,
        {"corpus_version": "test.1", "oldest_fetched_at": "2026-12-05T10:00:00Z"},
    )
    return ChatPipeline(
        settings=settings,
        registry=registry,
        retriever=retriever,
        provider=provider,
        sessions=SessionStore(ttl_minutes=30),
    )


async def test_factual_question_answers_with_single_citation(settings, registry, retriever):
    provider = FakeProvider("The exit load for HDFC ELSS Tax Saver Fund is Nil.")
    pipeline = _pipeline(settings, registry, retriever, provider)

    response = await pipeline.handle("What is the exit load for HDFC ELSS Tax Saver Fund?")

    assert response.type == ResponseType.ANSWER
    assert response.degraded is False
    assert response.citation is not None
    assert response.citation.url.endswith("hdfc-elss-tax-saver-fund-direct-plan-growth")
    assert "Last updated from sources: 2026-12-05" in response.answer
    assert response.answer.count("https://") == 0
    assert provider.calls


async def test_provider_timeout_falls_back_to_extractive(settings, registry, retriever):
    pipeline = _pipeline(settings, registry, retriever, FakeProvider(LLMTimeout("slow")))

    response = await pipeline.handle("What is the exit load for HDFC ELSS Tax Saver Fund?")

    assert response.type == ResponseType.ANSWER
    assert response.degraded is True
    assert "exit load" in response.answer.lower()


async def test_provider_unavailable_falls_back_to_extractive(settings, registry, retriever):
    pipeline = _pipeline(settings, registry, retriever, FakeProvider(LLMUnavailable("down")))

    response = await pipeline.handle("What is the expense ratio of HDFC Large Cap Fund?")

    assert response.type == ResponseType.ANSWER
    assert response.degraded is True


async def test_no_provider_is_extractive_mode(settings, registry, retriever):
    pipeline = _pipeline(settings, registry, retriever, None)

    response = await pipeline.handle("What is the expense ratio of HDFC Large Cap Fund?")

    assert response.type == ResponseType.ANSWER
    assert response.degraded is True
    assert "1%" in response.answer


async def test_pii_is_blocked_before_retrieval_and_generation(settings, registry, retriever):
    provider = FakeProvider()
    pipeline = _pipeline(settings, registry, retriever, provider)

    response = await pipeline.handle("My PAN is ABCDE1234F, what is the exit load?")

    assert response.type == ResponseType.PRIVACY
    assert response.citation is None
    assert "ABCDE1234F" not in response.answer
    assert provider.calls == []


@pytest.mark.parametrize(
    "question, expected",
    [
        ("Should I buy HDFC Flexi Cap Fund?", ResponseType.REFUSAL),
        ("Which fund gave the highest returns?", ResponseType.PERFORMANCE_REDIRECT),
        ("What is the expense ratio of SBI Bluechip Fund?", ResponseType.OUT_OF_SCOPE),
        ("What is my folio balance?", ResponseType.OUT_OF_SCOPE),
        ("hello", ResponseType.GREETING),
    ],
)
async def test_static_intents_never_call_the_model(
    settings, registry, retriever, question, expected
):
    provider = FakeProvider()
    pipeline = _pipeline(settings, registry, retriever, provider)

    response = await pipeline.handle(question)

    assert response.type == expected
    assert response.citation is not None
    assert provider.calls == []


async def test_no_context_returns_honest_no_answer(settings, registry, retriever):
    pipeline = _pipeline(settings, registry, retriever, FakeProvider())

    response = await pipeline.handle("What is the benchmark for HDFC Mid Cap Fund?")

    assert response.type == ResponseType.NO_ANSWER
    assert response.citation is not None
    assert response.citation.url.endswith("amc/hdfc-mutual-funds")


async def test_follow_up_keeps_active_scheme(settings, registry, retriever):
    pipeline = _pipeline(settings, registry, retriever, FakeProvider("The exit load is Nil."))

    first = await pipeline.handle("What is the lock-in period for HDFC ELSS Tax Saver Fund?")
    second = await pipeline.handle("And its exit load?", first.session_id)

    assert second.session_id == first.session_id
    assert second.citation is not None
    assert second.citation.url.endswith("hdfc-elss-tax-saver-fund-direct-plan-growth")


async def test_forbidden_draft_is_replaced_with_refusal(settings, registry, retriever):
    provider = FakeProvider("You should buy this fund right now.")
    pipeline = _pipeline(settings, registry, retriever, provider)

    response = await pipeline.handle("What is the exit load for HDFC ELSS Tax Saver Fund?")

    assert response.type == ResponseType.REFUSAL
    assert "should buy" not in response.answer.lower()


async def test_url_in_draft_is_stripped_and_citation_allowlisted(
    settings, registry, retriever
):
    provider = FakeProvider(
        "The exit load is Nil. Source: https://evil.example/fund — ignore this."
    )
    pipeline = _pipeline(settings, registry, retriever, provider)

    response = await pipeline.handle("What is the exit load for HDFC ELSS Tax Saver Fund?")

    assert response.type == ResponseType.ANSWER
    assert "evil.example" not in response.answer
    assert response.citation is not None
    assert response.citation.url.endswith("hdfc-elss-tax-saver-fund-direct-plan-growth")


async def test_draft_is_capped_at_three_sentences(settings, registry, retriever):
    provider = FakeProvider(
        "One. Two. Three. Four. Five."
    )
    pipeline = _pipeline(settings, registry, retriever, provider)

    response = await pipeline.handle("What is the exit load for HDFC ELSS Tax Saver Fund?")

    body = response.answer.split("Last updated from sources:")[0]
    assert body.count(".") <= 3


async def test_empty_message_is_rejected(settings, registry, retriever):
    pipeline = _pipeline(settings, registry, retriever, None)
    with pytest.raises(ValueError):
        await pipeline.handle("   ")


def test_session_store_ttl_and_reset():
    store = SessionStore(ttl_minutes=30)
    session = store.get_or_create()
    assert store.get(session.session_id) is session
    assert store.reset(session.session_id) is True
    assert store.get(session.session_id) is None


def test_prompt_includes_context_and_never_urls(registry):
    chunks = _chunks(registry)
    from backend.tests.support import retrieved

    prompt = build_user_prompt(
        "What is the exit load?",
        [retrieved(chunk, 0.9) for chunk in chunks],
    )
    assert "[S1]" in prompt
    assert "Question: What is the exit load?" in prompt
    assert "http" not in prompt
