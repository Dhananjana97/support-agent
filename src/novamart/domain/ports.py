"""Interfaces the domain depends on. The data layer implements them."""
from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from novamart.domain.models import AgentResponse, Order, SessionState


class OrderRepository(Protocol):
    def find(self, order_id: str) -> Order | None: ...
    def for_email(self, email: str) -> list[Order]: ...


class SessionStore(Protocol):
    def get(self, conversation_id: str) -> SessionState: ...
    def exists(self, conversation_id: str) -> bool: ...
    def save(self, session: SessionState) -> None: ...


class EventSink(Protocol):
    def record(self, entry: dict) -> None: ...


class AgentGateway(Protocol):
    def start_conversation(self) -> str: ...
    # on_delta: optional callback receiving reply text pieces as they stream in (M2 streaming).
    def respond(self, conversation_id: str, message: str, pending_outputs: list[tuple[str, dict]] = (),
                on_delta: Callable[[str], None] | None = None) -> AgentResponse: ...
    def submit_tool_outputs(self, conversation_id: str, outputs: list[tuple[str, dict]],
                            on_delta: Callable[[str], None] | None = None) -> AgentResponse: ...
