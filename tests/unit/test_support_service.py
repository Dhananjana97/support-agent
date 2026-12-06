from novamart.data.memory_sessions import InMemorySessionStore
from novamart.domain.services.support_service import SAFE_ERROR_REPLY, SupportService
from tests.fakes import FakeGateway, make_settings, reply_with


def make_service(tmp_path, scripted, **kw):
    gateway = FakeGateway(scripted)
    service = SupportService(gateway, InMemorySessionStore(), make_settings(tmp_path), **kw)
    return service, gateway


def test_simple_reply(tmp_path):
    service, gateway = make_service(tmp_path, [reply_with("Hello!", sources=["shipping_faq.docx"])])
    cid = service.start_conversation()
    result = service.ask(cid, "Hi")
    assert result.reply == "Hello!" and result.sources == ["shipping_faq.docx"]
    assert result.usage == {"input_tokens": 10, "output_tokens": 5}
    assert gateway.calls == [("respond", cid, "Hi")]


def test_blocked_input_skips_model(tmp_path):
    service, gateway = make_service(tmp_path, [])
    assert service.ask(service.start_conversation(), "   ").blocked == "empty"
    assert gateway.calls == []


def test_safe_reply_on_gateway_error(tmp_path):
    service, _ = make_service(tmp_path, [TimeoutError("boom")])
    result = service.ask(service.start_conversation(), "Hi")
    assert result.reply == SAFE_ERROR_REPLY and result.error == "TimeoutError"


def test_turn_counter_saved(tmp_path):
    service, _ = make_service(tmp_path, [reply_with("a"), reply_with("b")])
    cid = service.start_conversation()
    service.ask(cid, "one")
    service.ask(cid, "two")
    assert service.sessions.get(cid).turns == 2
