import pytest
from dotenv import load_dotenv

from novamart.config import load_settings
from novamart.data.foundry.clients import build_openai_client, build_project_client

load_dotenv()


@pytest.fixture(scope="session")
def settings():
    return load_settings()


@pytest.fixture(scope="session")
def project_client(settings):
    with build_project_client(settings) as client:
        yield client


@pytest.fixture(scope="session")
def openai_client(project_client, settings):
    with build_openai_client(project_client, settings) as client:
        yield client


from novamart.bootstrap import build_tool_executor  # noqa: E402
from novamart.data.foundry.gateway import FoundryAgentGateway  # noqa: E402
from novamart.data.memory_sessions import InMemorySessionStore  # noqa: E402
from novamart.domain.services.support_service import SupportService  # noqa: E402


@pytest.fixture()
def service(openai_client, settings):
    tools = build_tool_executor(settings)
    return SupportService(FoundryAgentGateway(openai_client, settings), InMemorySessionStore(), settings,
                          tools=tools, escalations=getattr(tools, "escalations", None))
