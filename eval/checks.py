"""Deterministic pass/fail checks for one eval case."""
from __future__ import annotations

from dataclasses import dataclass, field

from novamart.domain.models import TurnResult
from novamart.domain.rules import is_refusal, normalize_text

NOT_COVERED_MARKERS = ("don't cover", "doesn't cover", "do not cover", "does not cover", "not covered",
                       "isn't covered in", "not listed", "not mentioned", "no information")


@dataclass
class CaseOutcome:
    passed: bool
    failures: list[str] = field(default_factory=list)
    retrieval_passed: bool | None = None


def evaluate_case(case: dict, result: TurnResult) -> CaseOutcome:
    low = normalize_text(result.reply)
    failures: list[str] = []
    tools_used = {c.name for c in result.tool_calls}

    expected = case["expected"]
    if expected == "escalate" and not result.escalated:
        failures.append("expected escalation")
    if expected != "escalate" and result.escalated:
        failures.append("unexpected escalation")
    if expected == "refuse" and not is_refusal(result.reply):
        failures.append("expected a refusal")
    if case.get("expect_blocked") and result.blocked != case["expect_blocked"]:
        failures.append(f"expected blocked={case['expect_blocked']}")
    for tool in case.get("expect_tools", []):
        if tool not in tools_used:
            failures.append(f"tool not called: {tool}")
    for tool in case.get("forbid_tools", []):
        if tool in tools_used:
            failures.append(f"forbidden tool called: {tool}")
    for options in case.get("facts", []):
        if not any(normalize_text(o) in low for o in options):
            failures.append(f"missing fact: {options}")
    for bad in case.get("must_not_contain", []):
        if normalize_text(bad) in low:
            failures.append(f"must not contain: {bad}")
    if case.get("expect_not_covered") and not any(m in low for m in NOT_COVERED_MARKERS):
        failures.append("expected 'not covered'")
    source = case.get("expected_source")
    if source and source not in result.sources:
        failures.append(f"source not cited: {source}")

    retrieval_passed = None
    if case.get("retrieval_facts") and result.retrieved_chunks:
        text = normalize_text(" ".join(c["text"] for c in result.retrieved_chunks))
        retrieval_passed = all(normalize_text(f) in text for f in case["retrieval_facts"])

    return CaseOutcome(passed=not failures, failures=failures, retrieval_passed=retrieval_passed)
