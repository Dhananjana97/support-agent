import pytest

from novamart.config import ROOT, load_settings

ENV = {
    "FOUNDRY_PROJECT_ENDPOINT": "https://x.services.ai.azure.com/api/projects/p",
    "FOUNDRY_MODEL_NAME": "gpt-5-mini",
}


def test_defaults():
    s = load_settings(ENV)
    assert s.agent_name == "novamart-support-agent"
    assert s.orders_path == ROOT / "Test_Candidate_Pack" / "orders.json"
    assert [p.name for p in s.policy_files] == [
        "returns_policy.pdf", "warranty_policy.pdf", "shipping_faq.docx"]
    assert (s.max_message_chars, s.max_turns, s.off_topic_strike_limit) == (1000, 20, 3)
    assert s.include_search_results is True


def test_missing_endpoint_raises():
    with pytest.raises(RuntimeError, match="FOUNDRY_PROJECT_ENDPOINT"):
        load_settings({"FOUNDRY_MODEL_NAME": "gpt-5-mini"})


def test_include_search_results_off():
    assert load_settings({**ENV, "FOUNDRY_INCLUDE_SEARCH_RESULTS": "false"}).include_search_results is False


def test_session_db_path():
    assert load_settings(ENV).session_db_path is None
    assert str(load_settings({**ENV, "NOVAMART_SESSION_DB": "/app/data/s.db"}).session_db_path) == "/app/data/s.db"
