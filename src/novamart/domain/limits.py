"""Cheap input checks that run before any model call (FR-10.3, FR-10.4)."""
from __future__ import annotations

from dataclasses import dataclass

from novamart.domain.models import SessionState


@dataclass(frozen=True)
class InputCheck:
    code: str
    reply: str


def check_input(message: str, session: SessionState, *, max_chars: int, max_turns: int,
                strike_limit: int) -> InputCheck | None:
    text = message.strip()
    if not text:
        return InputCheck("empty", "How can I help with your NovaMart order, return, warranty or delivery?")
    if len(text) > max_chars:
        return InputCheck("too_long", f"That message is a bit long for me. Please keep it under {max_chars} "
                                      "characters and focus on your NovaMart question.")
    if session.turns >= max_turns:
        return InputCheck("turn_limit", "This conversation has reached its length limit. "
                                        "Please start a new chat or visit the NovaMart Help Centre.")
    if session.off_topic_count >= strike_limit:
        return InputCheck("off_topic_limit", "I can only help with NovaMart orders, returns, warranty and "
                                             "shipping. For anything else, please visit the NovaMart Help Centre.")
    return None
