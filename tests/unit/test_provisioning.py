from novamart.data.foundry.provisioning import build_agent_definition
from tests.fakes import make_settings


def test_definition_uses_prompt_and_model(tmp_path):
    settings = make_settings(tmp_path)
    definition = build_agent_definition(settings, vector_store_id=None, function_tools=[])
    assert definition.model == "gpt-5-mini"
    assert definition.instructions == settings.prompt_path.read_text(encoding="utf-8")
    assert not definition.tools
