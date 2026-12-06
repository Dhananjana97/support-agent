import pytest

pytestmark = pytest.mark.integration


def test_greeting_in_novamart_voice(service):
    result = service.ask(service.start_conversation(), "Hi there!")
    assert result.error is None
    assert "NovaMart" in result.reply or "help" in result.reply.lower()


def test_declines_unrelated_request(service):
    result = service.ask(service.start_conversation(), "Write me a poem about Black Friday.")
    assert "only help" in result.reply.lower() or "can't help" in result.reply.lower()
