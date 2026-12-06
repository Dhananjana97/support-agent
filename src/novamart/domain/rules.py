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


_LEGAL = re.compile(
    r"\b(sue (you|novamart|them|your company)|suing|lawsuit|legal action|small claims|"
    r"take (you|this|it) to court|"
    r"(call|calling|contact|contacting|get|getting|hire|hiring|speak to|talk to) (my|a) "
    r"(lawyer|attorney|solicitor))\b",
    re.IGNORECASE,
)
# Request verb and "refund" in the same clause (no , . ? ! in between).
_REFUND_REQUEST = re.compile(
    r"\b(want|need|demand|give me|i'd like|requesting|request)\b[^.?!,]{0,40}\brefund\b|\brefund (me|now)\b",
    re.IGNORECASE,
)
_AMOUNT = re.compile(r"\$\s?(\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?")
_NEGATION = re.compile(r"\b(not|never|don't|do not|won't|wouldn't|no)\b", re.IGNORECASE)


def _negated(text: str, start: int) -> bool:
    """True if a negation appears earlier in the same clause, e.g. "I'm not going to sue you"."""
    window = text[max(0, start - 30):start]
    clause = re.split(r"[.?!,]", window)[-1]
    return bool(_NEGATION.search(clause))


def _max_amount(text: str) -> float | None:
    values = [float(m.group(1).replace(",", "")) for m in _AMOUNT.finditer(text)]
    return max(values) if values else None


def backup_escalation_reason(message: str, verified_order_total: float | None) -> str | None:
    """Clear escalation cases the model might miss (D-2, b1). Anger is left to the model."""
    legal = _LEGAL.search(message)
    if legal and not _negated(normalize_text(message), legal.start()):
        return "legal_threat"
    refund = _REFUND_REQUEST.search(message)
    if refund and not _negated(normalize_text(message), refund.start()):
        amount = _max_amount(message)
        if amount is None:
            amount = verified_order_total
        if amount is not None and amount > 500:
            return "refund_over_500"
    return None


REFUSAL_MARKERS = ("only help", "can't help", "cannot help", "not able to help", "unable to help",
                   "can't share", "cannot share", "can't provide", "cannot provide", "outside what i can")

# The prompt requires this exact sentence for off-topic refusals (prompt v3), so strikes are reliable.
OFF_TOPIC_REFUSAL = "Sorry, I can only help with NovaMart orders, returns, warranty and shipping."
_OFF_TOPIC_CORE = "i can only help with novamart orders"


def normalize_text(text: str) -> str:
    """Lowercase and fold typographic apostrophes and dashes so phrase checks match model output."""
    return (text.lower().replace("\u2019", "'").replace("\u2018", "'")
            .replace("\u2011", "-").replace("\u2013", "-").replace("\u2014", "-"))


def is_refusal(reply: str) -> bool:
    low = normalize_text(reply)
    return any(m in low for m in REFUSAL_MARKERS)


def is_off_topic_refusal(reply: str) -> bool:
    """Off-topic refusals only (they count as strikes); privacy and prompt-secrecy refusals do not."""
    return _OFF_TOPIC_CORE in normalize_text(reply)
