"""Composition root: builds data-layer objects and wires them into domain services."""
from __future__ import annotations

from novamart.config import Settings
from novamart.data.foundry.clients import build_openai_client, build_project_client
from novamart.data.foundry.gateway import FoundryAgentGateway
from novamart.data.json_orders import JsonOrderRepository
from novamart.data.jsonl_sink import JsonlFileSink
from novamart.data.memory_sessions import InMemorySessionStore
from novamart.data.sqlite_sessions import SqliteSessionStore
from novamart.data.telemetry import TracedSupportService, TracingToolExecutor, setup_tracing
from novamart.domain.services.support_service import SupportService
from novamart.domain.services.tools import ToolExecutor


def build_tool_executor(settings: Settings) -> ToolExecutor:
    return ToolExecutor(JsonOrderRepository.from_file(settings.orders_path),
                        JsonlFileSink(settings.escalation_log_path))


def build_session_store(settings: Settings):
    """The one place that picks the session store: SQLite when configured (M2), else in memory."""
    return SqliteSessionStore(settings.session_db_path) if settings.session_db_path else InMemorySessionStore()


def build_support_service(settings: Settings):
    tracer = setup_tracing(settings)  # before clients are created, so the SDK calls are instrumented
    openai_client = build_openai_client(build_project_client(settings), settings)
    tools = build_tool_executor(settings)
    if tracer:
        tools = TracingToolExecutor(tools, tracer, capture_content=settings.capture_content)
    service = SupportService(
        gateway=FoundryAgentGateway(openai_client, settings),
        sessions=build_session_store(settings),
        settings=settings,
        tools=tools,
        escalations=tools.escalations,
        refusals=JsonlFileSink(settings.refusal_log_path),
    )
    return TracedSupportService(service, tracer) if tracer else service
