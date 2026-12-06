"""Domain models. Pure Python: no I/O, no SDK types."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class OrderItem:
    name: str
    qty: int
    unit_price_usd: float


@dataclass(frozen=True)
class Order:
    order_id: str
    customer_email: str
    status: str
    order_date: str
    items: tuple[OrderItem, ...]
    total_usd: float
    shipping_usd: float
    tracking_number: str | None = None
    delivery_date: str | None = None
    estimated_delivery: str | None = None

    def public_view(self) -> dict:
        """What the model may see: everything except the customer's email."""
        view = {
            "order_id": self.order_id,
            "status": self.status,
            "order_date": self.order_date,
            "items": [{"name": i.name, "qty": i.qty} for i in self.items],
            "total_usd": self.total_usd,
            "shipping_usd": self.shipping_usd,
            "tracking_number": self.tracking_number,
        }
        if self.delivery_date:
            view["delivery_date"] = self.delivery_date
        if self.estimated_delivery:
            view["estimated_delivery"] = self.estimated_delivery
        return view


@dataclass
class SessionState:
    conversation_id: str
    verified_email: str | None = None
    last_order_total: float | None = None
    escalated_reasons: set[str] = field(default_factory=set)
    turns: int = 0
    off_topic_count: int = 0
    # Tool outputs that failed to reach the model (e.g. rate limit); sent with the next message.
    pending_tool_outputs: list[tuple[str, dict]] = field(default_factory=list)


@dataclass(frozen=True)
class FunctionCall:
    call_id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class AgentResponse:
    text: str
    function_calls: tuple[FunctionCall, ...] = ()
    sources: tuple[str, ...] = ()
    chunks: tuple[dict, ...] = ()
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class ToolCallRecord:
    name: str
    arguments: dict
    output: dict


@dataclass
class TurnResult:
    reply: str
    sources: list[str] = field(default_factory=list)
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    escalated: bool = False
    escalation_source: str | None = None
    retrieved_chunks: list[dict] = field(default_factory=list)
    usage: dict = field(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0})
    blocked: str | None = None
    error: str | None = None


class ContentFiltered(Exception):
    """The platform's safety filter (e.g. Prompt Shields) blocked the message before the model saw it."""


class MissingToolOutput(Exception):
    """The conversation holds a function call with no output, so the platform rejects new input."""

    def __init__(self, call_id: str) -> None:
        super().__init__(f"no tool output for function call {call_id}")
        self.call_id = call_id
