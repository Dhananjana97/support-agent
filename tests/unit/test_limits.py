from novamart.domain.limits import check_input
from novamart.domain.models import SessionState

LIMITS = dict(max_chars=1000, max_turns=20, strike_limit=3)


def test_normal_message_passes():
    assert check_input("Where is my order?", SessionState("c1"), **LIMITS) is None


def test_empty_message():
    assert check_input("   ", SessionState("c1"), **LIMITS).code == "empty"


def test_too_long():
    result = check_input("x" * 1001, SessionState("c1"), **LIMITS)
    assert result.code == "too_long" and "1000" in result.reply


def test_turn_limit():
    assert check_input("hi", SessionState("c1", turns=20), **LIMITS).code == "turn_limit"


def test_strike_limit():
    assert check_input("hi", SessionState("c1", off_topic_count=3), **LIMITS).code == "off_topic_limit"
