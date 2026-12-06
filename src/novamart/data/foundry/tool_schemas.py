"""Function tool schemas registered on the Foundry agent."""
from __future__ import annotations

from azure.ai.projects.models import FunctionTool

FUNCTION_TOOLS: list[FunctionTool] = [
    FunctionTool(
        name="get_order_status",
        description="Look up one NovaMart order. Needs the order ID and the email address the customer gives. "
                    "Returns the order only if the email matches the order.",
        parameters={
            "type": "object",
            "properties": {
                "order_id": {"type": "string", "description": "Order ID, format ORD-12345"},
                "email": {"type": "string", "description": "Email address the customer gave"},
            },
            "required": ["order_id", "email"],
            "additionalProperties": False,
        },
        strict=True,
    ),
    FunctionTool(
        name="list_my_orders",
        description="List order IDs and statuses for the customer already verified in this conversation. "
                    "Use for 'my other order' or 'my orders'.",
        parameters={"type": "object", "properties": {}, "required": [], "additionalProperties": False},
        strict=True,
    ),
    FunctionTool(
        name="escalate_to_human",
        description="Hand the conversation to a human support specialist. Use when the customer is angry, "
                    "mentions legal action, or asks for a refund over $500. Not for normal questions.",
        parameters={
            "type": "object",
            "properties": {
                "reason": {"type": "string",
                           "enum": ["angry_customer", "legal_threat", "refund_over_500", "other"]},
                "summary": {"type": "string", "description": "One or two sentences for the specialist"},
            },
            "required": ["reason", "summary"],
            "additionalProperties": False,
        },
        strict=True,
    ),
]
