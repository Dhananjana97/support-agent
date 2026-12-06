from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from novamart.config import ROOT
from novamart.data.json_orders import JsonOrderRepository
from novamart.data.memory_sessions import InMemorySessionStore
from novamart.data.telemetry import TracedSupportService, TracingToolExecutor, setup_tracing
from novamart.domain.models import SessionState
from novamart.domain.services.support_service import SupportService
from novamart.domain.services.tools import ToolExecutor
from tests.fakes import FakeGateway, ListSink, call, make_settings, reply_with


def _tracer():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider.get_tracer("test"), exporter


def _tools(tracer):
    inner = ToolExecutor(JsonOrderRepository.from_file(ROOT / "Test_Candidate_Pack" / "orders.json"), ListSink())
    return TracingToolExecutor(inner, tracer)


def test_tool_span_has_name_and_result_but_no_email():
    tracer, exporter = _tracer()
    out = _tools(tracer).execute("get_order_status",
                                 '{"order_id": "ORD-10422", "email": "james.okafor@example.com"}', SessionState("c1"))
    assert out["found"] is True
    span = exporter.get_finished_spans()[0]
    assert span.name == "execute_tool get_order_status"
    assert span.attributes["gen_ai.tool.name"] == "get_order_status"
    assert span.attributes["novamart.tool.found"] is True
    assert "james.okafor" not in str(dict(span.attributes))


def test_tool_executor_wrapper_keeps_escalation_sink():
    tracer, _ = _tracer()
    assert isinstance(_tools(tracer).escalations, ListSink)


def test_turn_span_wraps_tool_span(tmp_path):
    tracer, exporter = _tracer()
    scripted = [reply_with(calls=[call("list_my_orders", {})]), reply_with("You have no verified orders yet.")]
    inner = SupportService(FakeGateway(scripted), InMemorySessionStore(), make_settings(tmp_path), tools=_tools(tracer))
    service = TracedSupportService(inner, tracer)
    cid = service.start_conversation()
    service.ask(cid, "my orders?")
    spans = {s.name: s for s in exporter.get_finished_spans()}
    turn, tool = spans["customer turn"], spans["execute_tool list_my_orders"]
    assert tool.parent.span_id == turn.context.span_id
    assert turn.attributes["novamart.conversation_id"] == cid
    assert turn.attributes["novamart.escalated"] is False
    assert service.sessions is inner.sessions


def test_setup_tracing_off_returns_none(tmp_path):
    assert setup_tracing(make_settings(tmp_path)) is None


import json  # noqa: E402

ARGS = '{"order_id": "ORD-10422", "email": "james.okafor@example.com"}'


def _content_tools(tracer, capture):
    inner = ToolExecutor(JsonOrderRepository.from_file(ROOT / "Test_Candidate_Pack" / "orders.json"), ListSink())
    return TracingToolExecutor(inner, tracer, capture_content=capture)


def test_tool_span_records_arguments_and_result_when_capture_on():
    tracer, exporter = _tracer()
    out = _content_tools(tracer, True).execute("get_order_status", ARGS, SessionState("c1"))
    attrs = exporter.get_finished_spans()[0].attributes
    assert attrs["gen_ai.tool.call.arguments"] == ARGS
    assert json.loads(attrs["gen_ai.tool.call.result"]) == out


def test_tool_span_has_no_content_when_capture_off():
    tracer, exporter = _tracer()
    _content_tools(tracer, False).execute("get_order_status", ARGS, SessionState("c1"))
    attrs = exporter.get_finished_spans()[0].attributes
    assert "gen_ai.tool.call.arguments" not in attrs and "gen_ai.tool.call.result" not in attrs


def test_capture_content_setting_from_env():
    from novamart.config import load_settings
    env = {"FOUNDRY_PROJECT_ENDPOINT": "https://x/api/projects/p", "FOUNDRY_MODEL_NAME": "m"}
    assert load_settings(env).capture_content is False
    assert load_settings({**env, "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT": "true"}).capture_content is True


def test_traced_stream_keeps_tool_span_under_turn_span(tmp_path):
    tracer, exporter = _tracer()
    scripted = [reply_with(calls=[call("list_my_orders", {})]), reply_with("No verified orders yet.")]
    inner = SupportService(FakeGateway(scripted), InMemorySessionStore(), make_settings(tmp_path), tools=_tools(tracer))
    service = TracedSupportService(inner, tracer)
    events = list(service.ask_stream(service.start_conversation(), "my orders?"))
    assert events[-1]["type"] == "done"
    spans = {s.name: s for s in exporter.get_finished_spans()}
    assert spans["execute_tool list_my_orders"].parent.span_id == spans["customer turn"].context.span_id
