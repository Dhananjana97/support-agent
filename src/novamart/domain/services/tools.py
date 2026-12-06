"""Tool functions the agent can call. Depend only on ports and the domain."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from novamart.domain.models import SessionState
from novamart.domain.ports import EventSink, OrderRepository
from novamart.domain.rules import normalize_email, normalize_order_id

log = logging.getLogger(__name__)

ESCALATION_REASONS = ("angry_customer", "legal_threat", "refund_over_500", "other")

NO_MATCH = {"found": False,
            "message": "No order matches that order ID and email address. Ask the customer to check both."}


def get_order_status(order_id: str, email: str, *, session: SessionState, orders: OrderRepository) -> dict:
    oid, mail = normalize_order_id(order_id), normalize_email(email)
    if not oid or not mail:
        return {"found": False,
                "message": "Ask for the order ID (format ORD-12345) and the email address used for the order."}
    if session.verified_email and mail != session.verified_email:
        return {"found": False,
                "message": "This conversation is already verified for a different email address. "
                           "Only orders for that email can be looked up here."}
    order = orders.find(oid)
    if order is None or order.customer_email != mail:
        return NO_MATCH
    session.verified_email = mail
    session.last_order_total = order.total_usd
    return {"found": True, "order": order.public_view()}


def list_my_orders(*, session: SessionState, orders: OrderRepository) -> dict:
    if not session.verified_email:
        return {"orders": [], "message": "No order verified yet. Ask for an order ID and email first."}
    return {"orders": [{"order_id": o.order_id, "status": o.status}
                       for o in orders.for_email(session.verified_email)]}


def escalate_to_human(reason: str, summary: str, *, session: SessionState, sink: EventSink,
                      source: str = "agent", now: datetime | None = None) -> dict:
    key = reason if reason in ESCALATION_REASONS else "other"
    if key in session.escalated_reasons:
        return {"escalated": True, "already_escalated": True,
                "message": "Already escalated. Reassure the customer a specialist will follow up."}
    sink.record({
        "timestamp": (now or datetime.now(timezone.utc)).isoformat(),
        "conversation_id": session.conversation_id,
        "reason": key,
        "summary": (summary or "").strip()[:1000],
        "source": source,
    })
    session.escalated_reasons.add(key)
    return {"escalated": True, "already_escalated": False,
            "message": "Escalation recorded. Tell the customer a NovaMart support specialist will follow up. "
                       "Do not promise a refund or any outcome."}


class ToolExecutor:
    def __init__(self, orders: OrderRepository, escalations: EventSink) -> None:
        self.orders = orders
        self.escalations = escalations

    def execute(self, name: str, arguments_json: str, session: SessionState) -> dict:
        try:
            args = json.loads(arguments_json or "{}")
        except json.JSONDecodeError:
            return {"error": "Tool arguments were not valid JSON."}
        try:
            if name == "get_order_status":
                return get_order_status(args.get("order_id", ""), args.get("email", ""),
                                        session=session, orders=self.orders)
            if name == "list_my_orders":
                return list_my_orders(session=session, orders=self.orders)
            if name == "escalate_to_human":
                return escalate_to_human(args.get("reason", "other"), args.get("summary", ""),
                                         session=session, sink=self.escalations)
        except Exception:
            log.exception("Tool %s failed", name)
            return {"error": "The tool failed. Apologise and offer to connect the customer with a person."}
        return {"error": f"Unknown tool: {name}"}
