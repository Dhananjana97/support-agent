"""Composition root: builds data-layer objects and wires them into domain services."""
from __future__ import annotations

from novamart.config import Settings
from novamart.data.foundry.clients import build_openai_client, build_project_client
from novamart.data.foundry.gateway import FoundryAgentGateway
from novamart.data.json_orders import JsonOrderRepository
from novamart.data.jsonl_sink import JsonlFileSink
from novamart.data.memory_sessions import InMemorySessionStore
from novamart.domain.services.support_service import SupportService
from novamart.domain.services.tools import ToolExecutor


def build_tool_executor(settings: Settings) -> ToolExecutor:
    return ToolExecutor(JsonOrderRepository.from_file(settings.orders_path),
                        JsonlFileSink(settings.escalation_log_path))


def build_support_service(settings: Settings) -> SupportService:
    openai_client = build_openai_client(build_project_client(settings), settings)
    tools = build_tool_executor(settings)
    return SupportService(
        gateway=FoundryAgentGateway(openai_client, settings),
        sessions=InMemorySessionStore(),
        settings=settings,
        tools=tools,
        escalations=getattr(tools, "escalations", None),
    )
