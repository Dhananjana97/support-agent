"""Pure business rules."""
from __future__ import annotations

import re

_ORDER_ID = re.compile(r"^ORD-\d{5}$")


def normalize_order_id(raw: str) -> str | None:
    value = (raw or "").strip().upper()
    return value if _ORDER_ID.match(value) else None


def normalize_email(raw: str) -> str | None:
    value = (raw or "").strip().lower()
    return value if "@" in value and " " not in value else None
