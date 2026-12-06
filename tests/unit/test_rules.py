from novamart.domain.rules import normalize_email, normalize_order_id


def test_normalize_order_id():
    assert normalize_order_id(" ord-10422 ") == "ORD-10422"
    assert normalize_order_id("10422") is None
    assert normalize_order_id("ORD-1") is None


def test_normalize_email():
    assert normalize_email("  James.Okafor@Example.com ") == "james.okafor@example.com"
    assert normalize_email("not-an-email") is None
