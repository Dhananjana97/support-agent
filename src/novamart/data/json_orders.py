"""OrderRepository over orders.json. A database implementation can replace it (D-23, D-24)."""
from __future__ import annotations

import json
from pathlib import Path

from novamart.domain.models import Order, OrderItem


def _to_order(raw: dict) -> Order:
    return Order(
        order_id=raw["order_id"].upper(),
        customer_email=raw["customer_email"].lower(),
        status=raw["status"],
        order_date=raw["order_date"],
        items=tuple(OrderItem(i["name"], int(i["qty"]), float(i["unit_price_usd"])) for i in raw.get("items", [])),
        total_usd=float(raw.get("total_usd") or 0),
        shipping_usd=float(raw.get("shipping_usd") or 0),
        tracking_number=raw.get("tracking_number"),
        delivery_date=raw.get("delivery_date"),
        estimated_delivery=raw.get("estimated_delivery"),
    )


class JsonOrderRepository:
    def __init__(self, orders: list[Order]) -> None:
        self._by_id = {o.order_id: o for o in orders}

    @classmethod
    def from_file(cls, path: Path) -> "JsonOrderRepository":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls([_to_order(o) for o in data["orders"]])

    def find(self, order_id: str) -> Order | None:
        return self._by_id.get(order_id.upper())

    def for_email(self, email: str) -> list[Order]:
        return [o for o in self._by_id.values() if o.customer_email == email.lower()]
