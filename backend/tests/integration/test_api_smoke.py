"""API contract smoke tests against the real FastAPI app.

External dependencies (retrieval + LLM) are replaced through FastAPI dependency
overrides so these tests stay fast, deterministic, and offline. The full
pipeline is covered by ``test_pipeline.py`` and ``test_chat_api.py``.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app.api.chat import get_pipeline
from backend.app.main import app
from backend.app.models.schemas import ChatResponse, Citation, ResponseType
from backend.app.services.session import SessionStore


class _FakePipeline:
    def __init__(self) -> None:
        self.sessions = SessionStore()

    async def handle(self, message: str, session_id: str | None = None) -> ChatResponse:
        return ChatResponse(
            session_id=session_id or "test-session",
            message_id="test-message",
            type=ResponseType.ANSWER,
            answer="The expense ratio is 1.18%.\n\nLast updated from sources: 2026-12-05",
            citation=Citation(
                title="HDFC ELSS Tax Saver Fund",
                url="https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
                scheme="HDFC ELSS Tax Saver Fund Direct Plan Growth",
                category="ELSS",
            ),
            last_updated="2026-12-05",
            degraded=True,
        )


@pytest.fixture()
def client() -> TestClient:
    app.dependency_overrides[get_pipeline] = lambda: _FakePipeline()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_health_returns_contract_fields(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    required = {
        "status",
        "corpus_ready",
        "corpus_version",
        "active_collection",
        "model",
    }
    assert required <= set(body)
    assert body["status"] in {"ok", "setup"}
    assert isinstance(body["corpus_ready"], bool)
    assert body["model"]


def test_sources_endpoint_returns_exactly_five(client: TestClient) -> None:
    response = client.get("/api/sources")

    assert response.status_code == 200
    sources = response.json()
    assert len(sources) == 5
    assert {source["id"] for source in sources} == {
        "amc-overview",
        "hdfc-large-cap",
        "hdfc-flexi-cap",
        "hdfc-elss",
        "hdfc-mid-cap",
    }
    for source in sources:
        assert source["url"].startswith("https://groww.in/mutual-funds/")


def test_examples_endpoint_returns_questions(client: TestClient) -> None:
    response = client.get("/api/examples")

    assert response.status_code == 200
    examples = response.json()["examples"]
    assert len(examples) >= 1
    assert all(isinstance(item, str) and item for item in examples)


def test_chat_returns_typed_response(client: TestClient) -> None:
    response = client.post("/api/chat", json={"message": "What is the exit load?"})

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "answer"
    assert body["citation"]["url"].startswith("https://groww.in/mutual-funds/")
    assert "Last updated from sources:" in body["answer"]


def test_chat_rejects_empty_message(client: TestClient) -> None:
    response = client.post("/api/chat", json={"message": ""})

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "validation_error"


def test_chat_rejects_overlong_message(client: TestClient) -> None:
    response = client.post("/api/chat", json={"message": "x" * 501})

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "validation_error"


def test_session_reset_returns_ok(client: TestClient) -> None:
    response = client.post("/api/session/reset")

    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_debug_last_retrieval_is_404_for_unknown_session(client: TestClient) -> None:
    response = client.get("/api/debug/last-retrieval", params={"session_id": "missing"})

    assert response.status_code == 404
