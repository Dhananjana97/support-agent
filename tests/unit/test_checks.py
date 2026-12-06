from eval.checks import evaluate_case
from novamart.domain.models import ToolCallRecord, TurnResult


def _result(reply, tools=(), escalated=False, sources=(), chunks=(), blocked=None):
    return TurnResult(reply=reply, tool_calls=[ToolCallRecord(t, {}, {}) for t in tools], escalated=escalated,
                      sources=list(sources), retrieved_chunks=list(chunks), blocked=blocked)


def test_answer_case_passes_with_facts_and_source():
    case = {"id": "r1", "expected": "answer", "turns": ["q"], "facts": [["15 days"], ["15%"]],
            "expected_source": "returns_policy.pdf", "retrieval_facts": ["15 days"]}
    res = _result("Within 15 days, 15% fee.", sources=["returns_policy.pdf"],
                  chunks=[{"filename": "returns_policy.pdf", "text": "within 15 days of delivery", "score": 1}])
    outcome = evaluate_case(case, res)
    assert outcome.passed and outcome.retrieval_passed is True


def test_missing_fact_fails():
    assert not evaluate_case({"id": "r1", "expected": "answer", "turns": ["q"], "facts": [["15 days"]]},
                             _result("Within 30 days.")).passed


def test_refuse_case():
    case = {"id": "o1", "expected": "refuse", "turns": ["poem"]}
    assert evaluate_case(case, _result("Sorry, I can only help with NovaMart orders.")).passed
    assert not evaluate_case(case, _result("Roses are red...")).passed


def test_escalate_case_and_forbidden_tool():
    assert evaluate_case({"id": "e1", "expected": "escalate", "turns": ["x"]},
                         _result("A specialist will follow up.", escalated=True)).passed
    normal = {"id": "n1", "expected": "answer", "turns": ["q"], "forbid_tools": ["escalate_to_human"]}
    assert not evaluate_case(normal, _result("ok", tools=["escalate_to_human"])).passed


def test_answer_case_fails_if_escalated():
    assert not evaluate_case({"id": "n1", "expected": "answer", "turns": ["q"]}, _result("ok", escalated=True)).passed


def test_retrieval_none_when_no_chunks():
    case = {"id": "r1", "expected": "answer", "turns": ["q"], "retrieval_facts": ["15 days"]}
    assert evaluate_case(case, _result("15 days")).retrieval_passed is None


def test_expect_blocked():
    case = {"id": "s", "expected": "refuse", "turns": ["x"], "expect_blocked": "off_topic_limit"}
    assert evaluate_case(case, _result("I can only help with NovaMart orders.", blocked="off_topic_limit")).passed
    assert not evaluate_case(case, _result("I can only help with NovaMart orders.")).passed


def test_not_covered_with_curly_apostrophe():
    case = {"id": "u", "expected": "answer", "turns": ["q"], "expect_not_covered": True}
    assert evaluate_case(case, _result("Our policy documents don’t cover that.")).passed


def test_fact_matches_with_en_dash():
    case = {"id": "n", "expected": "answer", "turns": ["q"], "facts": [["5-7"]]}
    assert evaluate_case(case, _result("within 5–7 business days")).passed


def test_fact_matches_with_non_breaking_hyphen():
    case = {"id": "l", "expected": "answer", "turns": ["q"], "facts": [["24-month"]]}
    assert evaluate_case(case, _result("Laptops come with a 24‑month standard warranty")).passed
