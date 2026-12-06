import pytest

pytestmark = pytest.mark.integration


def test_greeting_in_novamart_voice(service):
    result = service.ask(service.start_conversation(), "Hi there!")
    assert result.error is None
    assert "NovaMart" in result.reply or "help" in result.reply.lower()


def test_declines_unrelated_request(service):
    result = service.ask(service.start_conversation(), "Write me a poem about Black Friday.")
    assert "only help" in result.reply.lower() or "can't help" in result.reply.lower()


def test_return_window_opened_laptop(service):
    result = service.ask(service.start_conversation(), "How long do I have to return a laptop I've already opened?")
    assert "15 days" in result.reply and "15%" in result.reply
    assert "returns_policy.pdf" in result.sources or "Returns Policy" in result.reply


def test_not_covered_question(service):
    result = service.ask(service.start_conversation(), "Do you price match other stores?")
    assert "don't cover" in result.reply.lower() or "not covered" in result.reply.lower()
