"""Create/update Foundry resources: vector store and agent definition."""
from __future__ import annotations

from azure.ai.projects.models import FileSearchTool, PromptAgentDefinition

from novamart.config import Settings


def build_agent_definition(settings: Settings, vector_store_id: str | None, function_tools: list) -> PromptAgentDefinition:
    tools = []
    if vector_store_id:
        tools.append(FileSearchTool(vector_store_ids=[vector_store_id]))
    tools.extend(function_tools)
    return PromptAgentDefinition(
        model=settings.model_name,
        instructions=settings.prompt_path.read_text(encoding="utf-8"),
        tools=tools or None,
    )
