import json
import logging

from novamart.data.memory_sessions import InMemorySessionStore
from novamart.domain.services.support_service import SupportService
from novamart.presentation.logging_setup import JsonFormatter
from tests.fakes import FakeGateway, make_settings, reply_with


def test_formatter_outputs_json():
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "turn", None, None)
    record.event = {"conversation_id": "c1", "latency_ms": 5}
    data = json.loads(JsonFormatter().format(record))
    assert data["message"] == "turn" and data["conversation_id"] == "c1" and data["level"] == "INFO"


def test_formatter_includes_exception():
    try:
        raise TimeoutError("boom")
    except TimeoutError:
        import sys
        record = logging.LogRecord("x", logging.ERROR, __file__, 1, "failed", None, sys.exc_info())
    assert "TimeoutError" in json.loads(JsonFormatter().format(record))["exception"]


def test_turn_event_logged_without_message_text(tmp_path, caplog):
    service = SupportService(FakeGateway([reply_with("ok")]), InMemorySessionStore(), make_settings(tmp_path))
    cid = service.start_conversation()
    with caplog.at_level(logging.INFO, logger="novamart.turn"):
        service.ask(cid, "my secret question")
    event = caplog.records[-1].event
    assert event["conversation_id"] == cid
    assert {"latency_ms", "tools", "escalated", "input_tokens", "output_tokens", "blocked", "error",
            "off_topic_count"} <= set(event)
    assert "my secret question" not in json.dumps(event)
