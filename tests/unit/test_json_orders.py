from novamart.config import ROOT
from novamart.data.json_orders import JsonOrderRepository

ORDERS = JsonOrderRepository.from_file(ROOT / "Test_Candidate_Pack" / "orders.json")


def test_find():
    order = ORDERS.find("ORD-10422")
    assert order.customer_email == "james.okafor@example.com"
    assert order.items[0].name == "AeroBuds Pro Earbuds"
    assert ORDERS.find("ORD-99999") is None


def test_for_email():
    assert [o.order_id for o in ORDERS.for_email("james.okafor@example.com")] == ["ORD-10422", "ORD-10436"]


def test_public_view_hides_email():
    view = ORDERS.find("ORD-10422").public_view()
    assert "customer_email" not in view and view["status"] == "Shipped"
