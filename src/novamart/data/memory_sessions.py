"""SessionStore implementation: process memory (M1). Swapped for SQLite in M2."""
from __future__ import annotations

from novamart.domain.models import SessionState


class InMemorySessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, SessionState] = {}

    def get(self, conversation_id: str) -> SessionState:
        if conversation_id not in self._sessions:
            self._sessions[conversation_id] = SessionState(conversation_id)
        return self._sessions[conversation_id]

    def exists(self, conversation_id: str) -> bool:
        return conversation_id in self._sessions

    def save(self, session: SessionState) -> None:
        self._sessions[session.conversation_id] = session
