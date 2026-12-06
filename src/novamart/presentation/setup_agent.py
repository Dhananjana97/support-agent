"""Create or update the NovaMart agent. Re-runnable: each run adds a new agent version (D-6)."""
from __future__ import annotations

from dotenv import load_dotenv

from novamart.config import load_settings
from novamart.data.foundry.clients import build_openai_client, build_project_client
from novamart.data.foundry.provisioning import build_agent_definition, ensure_vector_store
from novamart.data.foundry.tool_schemas import FUNCTION_TOOLS


def main() -> None:
    load_dotenv()
    settings = load_settings()
    with build_project_client(settings) as project_client, \
            build_openai_client(project_client, settings) as openai_client:
        vector_store_id = ensure_vector_store(openai_client, settings)
        function_tools = FUNCTION_TOOLS
        agent = project_client.agents.create_version(
            agent_name=settings.agent_name,
            definition=build_agent_definition(settings, vector_store_id, function_tools),
            description="NovaMart customer support agent",
        )
        print(f"Vector store {vector_store_id}; agent {agent.name} version {agent.version} ready")


if __name__ == "__main__":
    main()
