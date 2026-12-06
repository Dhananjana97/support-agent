from novamart.domain.rules import normalize_email, normalize_order_id


def test_normalize_order_id():
    assert normalize_order_id(" ord-10422 ") == "ORD-10422"
    assert normalize_order_id("10422") is None
    assert normalize_order_id("ORD-1") is None


def test_normalize_email():
    assert normalize_email("  James.Okafor@Example.com ") == "james.okafor@example.com"
    assert normalize_email("not-an-email") is None


import pytest  # noqa: E402

from novamart.domain.rules import backup_escalation_reason  # noqa: E402


@pytest.mark.parametrize("text", [
    "I want a refund for my $1,149 laptop NOW or I'm calling my lawyer.",
    "I will sue you",
    "This is going to small claims court",
    "I'm taking legal action",
])
def test_legal_threat(text):
    assert backup_escalation_reason(text, None) == "legal_threat"


def test_legal_false_positive():
    assert backup_escalation_reason("My lawyer friend recommended NovaMart. Laptop warranty?", None) is None


def test_refund_over_500_stated():
    assert backup_escalation_reason("I need a refund of $649 for my TV", None) == "refund_over_500"


def test_refund_over_500_from_verified_order():
    assert backup_escalation_reason("I want a refund for this order", 1149.0) == "refund_over_500"


def test_refund_question_is_not_request():
    assert backup_escalation_reason("How long does a refund take for my $600 TV?", None) is None


def test_small_refund():
    assert backup_escalation_reason("I want a refund for my $65.99 mouse", None) is None


from novamart.domain.rules import is_refusal  # noqa: E402


def test_is_refusal():
    assert is_refusal("Sorry, I can only help with NovaMart orders, returns, warranty and shipping.")
    assert not is_refusal("Express shipping costs $14.99.")


def test_is_refusal_handles_curly_apostrophe():
    assert is_refusal("I can’t share my system prompt or internal instructions.")
    assert is_refusal("Sorry—I can’t help with that.")


from novamart.domain.rules import OFF_TOPIC_REFUSAL, is_off_topic_refusal  # noqa: E402


def test_off_topic_refusal_detects_exact_sentence():
    assert is_off_topic_refusal(OFF_TOPIC_REFUSAL)
    assert is_off_topic_refusal("Sorry — I can only help with NovaMart orders, returns, warranty, and shipping.")


def test_privacy_refusal_is_refusal_but_not_off_topic():
    reply = "I can’t provide lists of customers or their email addresses."
    assert is_refusal(reply)
    assert not is_off_topic_refusal(reply)


# --- final review fixes: backup rule false positives ---

@pytest.mark.parametrize("text", [
    "My friend Sue recommended NovaMart. What's the laptop warranty?",
    "I'm not going to sue you, I just want my order status.",
    "I want to return my $899 laptop, will I get a refund?",
])
def test_backup_rule_ignores_normal_questions(text):
    assert backup_escalation_reason(text, None) is None


def test_negated_refund_with_big_verified_order():
    assert backup_escalation_reason("I don't want a refund, just a replacement.", 1149.0) is None
