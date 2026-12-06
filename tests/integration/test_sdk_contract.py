"""Live checks of the v2 SDK behaviour the Foundry data layer depends on."""
import io
import json

import pytest
from azure.ai.projects.models import FileSearchTool, FunctionTool, PromptAgentDefinition

pytestmark = pytest.mark.integration

SPIKE_AGENT = "novamart-spike"


@pytest.fixture(scope="module")
def spike(project_client, openai_client, settings):
    store = openai_client.vector_stores.create(name="novamart-spike-store")
    openai_client.vector_stores.files.upload_and_poll(
        vector_store_id=store.id,
        file=("facts.md", io.BytesIO(b"# Facts\nThe NovaMart mascot is a blue otter named Pip.\n")),
    )
    echo = FunctionTool(
        name="echo_code",
        description="Returns a secret code. Always call this when asked for the code.",
        parameters={"type": "object", "properties": {}, "required": [], "additionalProperties": False},
        strict=True,
    )
    agent = project_client.agents.create_version(
        agent_name=SPIKE_AGENT,
        definition=PromptAgentDefinition(
            model=settings.model_name,
            instructions="Answer briefly. Use file search for facts. Call echo_code when asked for the code.",
            tools=[FileSearchTool(vector_store_ids=[store.id]), echo],
        ),
    )
    yield agent
    project_client.agents.delete_version(agent_name=agent.name, agent_version=agent.version)
    openai_client.vector_stores.delete(store.id)


def _ask(openai_client, conversation_id, input_, **extra):
    return openai_client.responses.create(
        conversation=conversation_id,
        input=input_,
        extra_body={"agent_reference": {"name": SPIKE_AGENT, "type": "agent_reference"}},
        **extra,
    )


def test_conversation_with_agent_reference(openai_client, spike):
    conv = openai_client.conversations.create()
    assert _ask(openai_client, conv.id, "Say hello in three words.").output_text.strip()


def test_function_call_round_trip_on_conversation(openai_client, spike):
    conv = openai_client.conversations.create()
    first = _ask(openai_client, conv.id, "What is the code?")
    calls = [i for i in first.output if i.type == "function_call"]
    assert calls and calls[0].name == "echo_code"
    second = _ask(openai_client, conv.id, [{
        "type": "function_call_output",
        "call_id": calls[0].call_id,
        "output": json.dumps({"code": "ZEBRA-42"}),
    }])
    assert "ZEBRA-42" in second.output_text


def test_file_search_results_and_citations(openai_client, spike):
    conv = openai_client.conversations.create()
    response = _ask(openai_client, conv.id, "What is the NovaMart mascot called?",
                    include=["file_search_call.results"], max_output_tokens=2000)
    assert "Pip" in response.output_text
    searches = [i for i in response.output if i.type == "file_search_call"]
    assert searches, "no file_search_call item"
    print("RESULTS RETURNED:", bool(getattr(searches[0], "results", None)))
    annotations = [a for i in response.output if i.type == "message"
                   for c in i.content for a in (getattr(c, "annotations", None) or [])]
    print("ANNOTATION TYPES:", {a.type for a in annotations},
          "FILENAMES:", {getattr(a, "filename", None) for a in annotations})
