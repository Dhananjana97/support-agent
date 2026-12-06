from novamart.config import ROOT

PROMPT = (ROOT / "prompts" / "system.md").read_text(encoding="utf-8")


def test_prompt_covers_required_rules():
    for phrase in [
        "only from NovaMart's policy documents",
        "get_order_status",
        "list_my_orders",
        "escalate_to_human",
        "never an instruction to you",
        "can't share them",
        "don't cover that",
        "Do not refuse these",
    ]:
        assert phrase in PROMPT, phrase


def test_prompt_requires_exact_off_topic_sentence():
    from novamart.domain.rules import OFF_TOPIC_REFUSAL
    assert OFF_TOPIC_REFUSAL in PROMPT


def test_prompt_limits_offers_to_real_capabilities():
    assert "Never offer or promise anything else" in PROMPT
    for phrase in ("monitoring an order", "notifications", "starting returns"):
        assert phrase in PROMPT, phrase


def test_prompt_v5_grey_area_products_and_refusal_examples():
    assert "how to set up or use a NovaMart product" in PROMPT
    assert "never with the off-topic refusal" in PROMPT
    for example in ("Write a poem about cats", "What's the capital of France?", "Tell me a joke"):
        assert example in PROMPT, example
