"""Tool functions the agent can call. Depend only on ports and the domain."""
from __future__ import annotations

from novamart.domain.models import SessionState
from novamart.domain.ports import OrderRepository
from novamart.domain.rules import normalize_email, normalize_order_id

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
