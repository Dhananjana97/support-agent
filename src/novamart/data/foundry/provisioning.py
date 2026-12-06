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


def ensure_vector_store(openai_client, settings: Settings) -> str:
    """Reuse the named store if it holds all policy files; otherwise rebuild it."""
    expected = len(settings.policy_files)
    for store in openai_client.vector_stores.list():
        if store.name != settings.vector_store_name:
            continue
        files = list(openai_client.vector_stores.files.list(vector_store_id=store.id))
        if len(files) == expected and all(f.status == "completed" for f in files):
            return store.id
        openai_client.vector_stores.delete(vector_store_id=store.id)
        break
    store = openai_client.vector_stores.create(name=settings.vector_store_name)
    for path in settings.policy_files:
        with path.open("rb") as fh:
            openai_client.vector_stores.files.upload_and_poll(vector_store_id=store.id, file=fh)
    return store.id
