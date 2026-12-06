from novamart.data.foundry.tool_schemas import FUNCTION_TOOLS


def test_schemas_are_strict():
    by_name = {t.name: t for t in FUNCTION_TOOLS}
    assert {"get_order_status", "list_my_orders"} <= set(by_name)
    schema = by_name["get_order_status"].parameters
    assert schema["required"] == ["order_id", "email"] and schema["additionalProperties"] is False
