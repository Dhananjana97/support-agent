from novamart.data.sqlite_sessions import SqliteSessionStore
from novamart.domain.models import SessionState


def test_state_survives_new_store(tmp_path):
    db = tmp_path / "sessions.db"
    store = SqliteSessionStore(db)
    s = store.get("conv_1")
    s.verified_email = "james.okafor@example.com"
    s.last_order_total = 179.0
    s.escalated_reasons.add("legal_threat")
    s.turns, s.off_topic_count = 3, 1
    store.save(s)
    assert SqliteSessionStore(db).get("conv_1") == SessionState(
        "conv_1", "james.okafor@example.com", 179.0, {"legal_threat"}, 3, 1)


def test_exists(tmp_path):
    store = SqliteSessionStore(tmp_path / "s.db")
    assert not store.exists("x")
    store.save(store.get("x"))
    assert store.exists("x")


def test_service_works_with_sqlite(tmp_path):
    from novamart.domain.services.support_service import SupportService
    from tests.fakes import FakeGateway, make_settings, reply_with
    store = SqliteSessionStore(tmp_path / "s.db")
    service = SupportService(FakeGateway([reply_with("ok")]), store, make_settings(tmp_path))
    cid = service.start_conversation()
    service.ask(cid, "hi")
    assert SqliteSessionStore(tmp_path / "s.db").get(cid).turns == 1
