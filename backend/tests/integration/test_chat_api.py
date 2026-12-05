"""HTTP-level tests for the chat and session endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app.api.chat import get_pipeline, get_rate_limiter
from backend.app.main import app
from backend.app.models.schemas import ChatResponse, Citation, ResponseType
from backend.app.services.ratelimit import RateLimiter
from backend.app.services.session import SessionStore


class _EchoPipeline:
    def __init__(self) -> None:
        self.sessions = SessionStore()

    async def handle(self, message: str, session_id: str | None = None) -> ChatResponse:
        session = self.sessions.get_or_create(session_id)
        return ChatResponse(
            session_id=session.session_id,
            message_id="m-1",
            type=ResponseType.ANSWER,
            answer=f"Echo: {message}",
            citation=Citation(
                title="HDFC Mutual Fund",
                url="https://groww.in/mutual-funds/amc/hdfc-mutual-funds",
                scheme="HDFC Mutual Fund",
                category="AMC",
            ),
            last_updated="2026-12-05",
            degraded=True,
        )


@pytest.fixture()
def client() -> TestClient:
    pipeline = _EchoPipeline()
    limiter = RateLimiter(50)
    app.dependency_overrides[get_pipeline] = lambda: pipeline
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    with TestClient(app) as test_client:
        test_client.pipeline = pipeline  # type: ignore[attr-defined]
        yield test_client
    app.dependency_overrides.clear()


def test_chat_round_trip_and_session_continuity(client: TestClient) -> None:
    first = client.post("/api/chat", json={"message": "hello"})
    assert first.status_code == 200
    session_id = first.json()["session_id"]

    second = client.post(
        "/api/chat", json={"message": "again", "session_id": session_id}
    )
    assert second.status_code == 200
    assert second.json()["session_id"] == session_id


def test_rate_limit_returns_429(client: TestClient) -> None:
    limiter = RateLimiter(1)
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    assert client.post("/api/chat", json={"message": "one"}).status_code == 200
    blocked = client.post("/api/chat", json={"message": "two"})
    assert blocked.status_code == 429
    assert blocked.json()["detail"]["code"] == "rate_limited"


def test_session_reset_removes_session(client: TestClient) -> None:
    created = client.post("/api/chat", json={"message": "hello"}).json()["session_id"]

    reset = client.post("/api/session/reset", json={"session_id": created})
    assert reset.status_code == 200
    assert reset.json()["removed"] is True

    again = client.post("/api/session/reset", json={"session_id": created})
    assert again.json()["removed"] is False


def test_internal_error_is_redacted() -> None:
    class _Boom:
        sessions = SessionStore()

        async def handle(self, message: str, session_id: str | None = None):
            raise RuntimeError("secret internal detail /opt/app/token")

    app.dependency_overrides[get_pipeline] = lambda: _Boom()
    app.dependency_overrides[get_rate_limiter] = lambda: RateLimiter(50)
    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            response = test_client.post("/api/chat", json={"message": "hello"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "internal_error"
    assert "secret" not in response.text.lower()
    assert "traceback" not in response.text.lower()
