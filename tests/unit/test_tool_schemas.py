from novamart.data.foundry.tool_schemas import FUNCTION_TOOLS


def test_schemas_are_strict():
    by_name = {t.name: t for t in FUNCTION_TOOLS}
    assert {"get_order_status", "list_my_orders"} <= set(by_name)
    schema = by_name["get_order_status"].parameters
    assert schema["required"] == ["order_id", "email"] and schema["additionalProperties"] is False


from novamart.domain.services.tools import ESCALATION_REASONS  # noqa: E402


def test_escalation_enum_matches_domain():
    tool = next(t for t in FUNCTION_TOOLS if t.name == "escalate_to_human")
    assert tuple(tool.parameters["properties"]["reason"]["enum"]) == ESCALATION_REASONS
