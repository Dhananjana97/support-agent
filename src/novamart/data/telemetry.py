"""OpenTelemetry tracing (optional). Spans go over OTLP to the local Aspire Dashboard.

The domain stays tracing-free: these wrappers add spans around the domain's ToolExecutor and SupportService,
and bootstrap.py only uses them when NOVAMART_TRACING=otlp.
"""
from __future__ import annotations

import atexit
import json
import os

from novamart.config import Settings


def setup_tracing(settings: Settings):
    """Configure OTel + the Azure SDK's GenAI instrumentation. Returns a tracer, or None when tracing is off."""
    if settings.tracing != "otlp":
        return None
    from azure.core.settings import settings as azure_settings

    azure_settings.tracing_implementation = "opentelemetry"
    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(resource=Resource.create(
        {"service.name": os.environ.get("OTEL_SERVICE_NAME", "novamart-support")}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))  # endpoint from OTEL_EXPORTER_OTLP_ENDPOINT
    trace.set_tracer_provider(provider)
    atexit.register(provider.shutdown)  # flush spans when the CLI exits

    from azure.ai.projects.telemetry import AIProjectInstrumentor

    AIProjectInstrumentor().instrument()  # needs AZURE_EXPERIMENTAL_ENABLE_GENAI_TRACING=true
    return trace.get_tracer("novamart")


class TracingToolExecutor:
    """Adds one span per local tool call: tool name and result flags.

    Arguments and output (which can contain emails and order details) are recorded only when
    content capture is switched on (OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=true).
    """

    def __init__(self, inner, tracer, capture_content: bool = False) -> None:
        self.inner = inner
        self.tracer = tracer
        self.capture_content = capture_content
        self.escalations = inner.escalations

    def execute(self, name: str, arguments_json: str, session) -> dict:
        with self.tracer.start_as_current_span(f"execute_tool {name}") as span:
            span.set_attribute("gen_ai.operation.name", "execute_tool")
            span.set_attribute("gen_ai.tool.name", name)
            if self.capture_content:
                span.set_attribute("gen_ai.tool.call.arguments", arguments_json or "{}")
            output = self.inner.execute(name, arguments_json, session)
            if self.capture_content:
                span.set_attribute("gen_ai.tool.call.result", json.dumps(output))
            for key in ("found", "escalated", "already_escalated"):
                if key in output:
                    span.set_attribute(f"novamart.tool.{key}", bool(output[key]))
            if "orders" in output:
                span.set_attribute("novamart.tool.order_count", len(output["orders"]))
            if "error" in output:
                span.set_attribute("novamart.tool.error", True)
            return output


class TracedSupportService:
    """Wraps each customer turn in a root span so model calls and tool calls form one trace."""

    def __init__(self, inner, tracer) -> None:
        self.inner = inner
        self.tracer = tracer

    @property
    def sessions(self):
        return self.inner.sessions

    def start_conversation(self) -> str:
        return self.inner.start_conversation()

    def is_busy(self, conversation_id: str) -> bool:
        return self.inner.is_busy(conversation_id)

    def ask(self, conversation_id: str, message: str, on_delta=None):
        with self.tracer.start_as_current_span("customer turn") as span:
            span.set_attribute("novamart.conversation_id", conversation_id)
            result = self.inner.ask(conversation_id, message, on_delta)
            self._annotate(span, result)
            return result

    def ask_stream(self, conversation_id: str, message: str):
        with self.tracer.start_as_current_span("customer turn") as span:
            span.set_attribute("novamart.conversation_id", conversation_id)
            span.set_attribute("novamart.streamed", True)
            for event in self.inner.ask_stream(conversation_id, message):
                if event["type"] == "done":
                    self._annotate(span, event["result"])
                yield event

    @staticmethod
    def _annotate(span, result) -> None:
        span.set_attribute("novamart.escalated", result.escalated)
        span.set_attribute("novamart.escalation_source", result.escalation_source or "")
        span.set_attribute("novamart.blocked", result.blocked or "")
        span.set_attribute("novamart.error", result.error or "")
        span.set_attribute("novamart.sources", ",".join(result.sources))
        span.set_attribute("novamart.tool_calls", len(result.tool_calls))
        span.set_attribute("gen_ai.usage.input_tokens", result.usage["input_tokens"])
        span.set_attribute("gen_ai.usage.output_tokens", result.usage["output_tokens"])
