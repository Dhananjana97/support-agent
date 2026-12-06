from novamart.config import ROOT
from novamart.data.json_orders import JsonOrderRepository
from novamart.domain.models import SessionState
from novamart.domain.services.tools import NO_MATCH, get_order_status, list_my_orders

ORDERS = JsonOrderRepository.from_file(ROOT / "Test_Candidate_Pack" / "orders.json")


def test_match_returns_public_view_and_binds_email():
    session = SessionState("c1")
    out = get_order_status("ORD-10422", "james.okafor@example.com", session=session, orders=ORDERS)
    assert out["found"] is True and out["order"]["status"] == "Shipped"
    assert "customer_email" not in out["order"]
    assert session.verified_email == "james.okafor@example.com" and session.last_order_total == 179.0


def test_email_normalised():
    out = get_order_status("ord-10422", "  James.Okafor@Example.com ", session=SessionState("c1"), orders=ORDERS)
    assert out["found"] is True


def test_wrong_email_and_unknown_order_identical():
    wrong = get_order_status("ORD-10421", "someone.else@example.com", session=SessionState("c1"), orders=ORDERS)
    unknown = get_order_status("ORD-99999", "someone.else@example.com", session=SessionState("c2"), orders=ORDERS)
    assert wrong == unknown == NO_MATCH


def test_malformed_input_asks_for_details():
    out = get_order_status("12345", "james.okafor@example.com", session=SessionState("c1"), orders=ORDERS)
    assert out["found"] is False and "ORD-" in out["message"]


def test_bound_email_blocks_other_email():
    session = SessionState("c1", verified_email="james.okafor@example.com")
    out = get_order_status("ORD-10421", "priya.nair@example.com", session=session, orders=ORDERS)
    assert out["found"] is False and "order" not in out
    assert session.verified_email == "james.okafor@example.com"


def test_list_my_orders_requires_verified_email():
    assert list_my_orders(session=SessionState("c1"), orders=ORDERS)["orders"] == []


def test_list_my_orders_only_own():
    out = list_my_orders(session=SessionState("c1", verified_email="james.okafor@example.com"), orders=ORDERS)
    assert out["orders"] == [{"order_id": "ORD-10422", "status": "Shipped"},
                             {"order_id": "ORD-10436", "status": "Delivered"}]


from novamart.domain.services.tools import ToolExecutor  # noqa: E402
from tests.fakes import ListSink  # noqa: E402


def _executor():
    return ToolExecutor(ORDERS, ListSink())


def test_execute_dispatches():
    out = _executor().execute("get_order_status",
                              '{"order_id": "ORD-10422", "email": "james.okafor@example.com"}', SessionState("c1"))
    assert out["found"] is True


def test_execute_bad_json():
    assert "error" in _executor().execute("get_order_status", "{not json", SessionState("c1"))


def test_execute_unknown_tool():
    assert "error" in _executor().execute("drop_tables", "{}", SessionState("c1"))


from datetime import datetime, timezone  # noqa: E402

from novamart.domain.services.tools import escalate_to_human  # noqa: E402


def test_escalation_records_entry():
    sink, session = ListSink(), SessionState("conv_9")
    out = escalate_to_human("legal_threat", "Threatened lawyer", session=session, sink=sink,
                            now=datetime(2026, 12, 6, tzinfo=timezone.utc))
    assert out["escalated"] is True
    assert sink.entries == [{"timestamp": "2026-12-06T00:00:00+00:00", "conversation_id": "conv_9",
                             "reason": "legal_threat", "summary": "Threatened lawyer", "source": "agent"}]


def test_escalation_deduplicated_per_reason():
    sink, session = ListSink(), SessionState("c1")
    escalate_to_human("legal_threat", "a", session=session, sink=sink)
    assert escalate_to_human("legal_threat", "b", session=session, sink=sink)["already_escalated"] is True
    assert len(sink.entries) == 1


def test_unknown_reason_becomes_other():
    session = SessionState("c1")
    escalate_to_human("weird", "x", session=session, sink=ListSink())
    assert session.escalated_reasons == {"other"}
