"""In-memory, TTL-bounded chat session state (never written to disk)."""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass
class Turn:
    role: str
    text_redacted: str = ""
    type: str | None = None
    source_id: str | None = None


@dataclass
class Session:
    session_id: str
    turns: list[Turn] = field(default_factory=list)
    active_scheme_id: str | None = None
    created_at: str = field(default_factory=_now_iso)
    last_activity_monotonic: float = field(default_factory=time.monotonic)


class SessionStore:
    def __init__(self, ttl_minutes: int = 30, max_turns: int = 12) -> None:
        self._ttl_seconds = max(1, ttl_minutes) * 60
        self._max_turns = max(2, max_turns)
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def _expired(self, session: Session, now: float) -> bool:
        return now - session.last_activity_monotonic > self._ttl_seconds

    def _evict(self, now: float) -> None:
        stale = [key for key, value in self._sessions.items() if self._expired(value, now)]
        for key in stale:
            self._sessions.pop(key, None)

    def get_or_create(self, session_id: str | None = None) -> Session:
        now = time.monotonic()
        with self._lock:
            self._evict(now)
            if session_id and session_id in self._sessions:
                session = self._sessions[session_id]
                session.last_activity_monotonic = now
                return session
            session = Session(session_id=session_id or str(uuid.uuid4()))
            self._sessions[session.session_id] = session
            return session

    def get(self, session_id: str) -> Session | None:
        now = time.monotonic()
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            if self._expired(session, now):
                self._sessions.pop(session_id, None)
                return None
            return session

    def append_user(self, session: Session, text_redacted: str) -> None:
        with self._lock:
            session.turns.append(Turn(role="user", text_redacted=text_redacted))
            self._trim(session)
            session.last_activity_monotonic = time.monotonic()

    def append_assistant(self, session: Session, response_type: str, source_id: str | None) -> None:
        with self._lock:
            session.turns.append(Turn(role="assistant", type=response_type, source_id=source_id))
            self._trim(session)
            session.last_activity_monotonic = time.monotonic()

    def _trim(self, session: Session) -> None:
        if len(session.turns) > self._max_turns:
            session.turns = session.turns[-self._max_turns :]

    def set_active_scheme(self, session: Session, scheme_id: str | None) -> None:
        with self._lock:
            if scheme_id:
                session.active_scheme_id = scheme_id

    def history(self, session: Session, limit: int = 2) -> list[dict[str, str]]:
        with self._lock:
            recent = [turn for turn in session.turns if turn.text_redacted][-limit:]
            return [
                {"role": turn.role, "text_redacted": turn.text_redacted}
                for turn in recent
            ]

    def reset(self, session_id: str) -> bool:
        with self._lock:
            return self._sessions.pop(session_id, None) is not None

    def clear(self) -> None:
        with self._lock:
            self._sessions.clear()

    def count(self) -> int:
        with self._lock:
            return len(self._sessions)
