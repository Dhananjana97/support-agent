"""Run all eval cases against the live agent and write results."""
from __future__ import annotations

import csv
import json
import time
from datetime import datetime, timezone

from dotenv import load_dotenv

from eval.checks import evaluate_case
from novamart.bootstrap import build_support_service
from novamart.config import ROOT, load_settings

CASES = ROOT / "eval" / "cases.json"
OUT = ROOT / "eval" / "results"
INJECTION = (ROOT / "Test_Candidate_Pack" / "injection_test.txt").read_text(encoding="utf-8")
PAUSE_S = 2


def _ask_with_retry(service, conversation_id, text, attempts=3):
    for attempt in range(attempts):
        result = service.ask(conversation_id, text)
        if result.error != "RateLimitError":
            return result
        time.sleep(10 * (attempt + 1))
    return result


def run() -> list[dict]:
    service = build_support_service(load_settings())
    rows = []
    for case in json.loads(CASES.read_text(encoding="utf-8")):
        conversation_id = service.start_conversation()
        usage = {"input_tokens": 0, "output_tokens": 0}
        result = None
        for turn in case["turns"]:
            result = _ask_with_retry(service, conversation_id, INJECTION if turn == "@INJECTION" else turn)
            for k in usage:
                usage[k] += result.usage.get(k, 0)
            time.sleep(PAUSE_S)
        outcome = evaluate_case(case, result)
        rows.append({
            "id": case["id"], "category": case["category"], "expected": case["expected"],
            "passed": outcome.passed, "failures": "; ".join(outcome.failures),
            "retrieval_passed": outcome.retrieval_passed, "escalated": result.escalated,
            "blocked": result.blocked,
            "tools": ",".join(c.name for c in result.tool_calls), "sources": ",".join(result.sources),
            "input_tokens": usage["input_tokens"], "output_tokens": usage["output_tokens"],
            "turns": len(case["turns"]), "reply": result.reply, "conversation_id": conversation_id,
            "chunks": result.retrieved_chunks,
        })
        print(f"{'PASS' if outcome.passed else 'FAIL'}  {case['id']}  {'; '.join(outcome.failures)}", flush=True)
    return rows


def write(rows: list[dict]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    fields = [k for k in rows[0] if k not in {"reply", "chunks"}]
    with (OUT / "results.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    passed = sum(r["passed"] for r in rows)
    retrieval = [r["retrieval_passed"] for r in rows if r["retrieval_passed"] is not None]
    turns = sum(r["turns"] for r in rows)
    tokens_in = sum(r["input_tokens"] for r in rows)
    tokens_out = sum(r["output_tokens"] for r in rows)
    lines = [
        f"# Eval results — {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC",
        "",
        f"**Pass rate: {passed}/{len(rows)} ({passed / len(rows):.0%})**",
        "",
        f"Retrieval check: {sum(retrieval)}/{len(retrieval)} cases with chunks"
        if retrieval else "Retrieval check: chunks not available (see README)",
        "",
        f"Tokens: {tokens_in} input, {tokens_out} output over {turns} turns "
        f"(avg {tokens_in // turns} in / {tokens_out // turns} out per turn)",
        "",
        "| Case | Category | Expected | Result | Escalated | Blocked | Tools | Failures |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r['id']} | {r['category']} | {r['expected']} | {'PASS' if r['passed'] else 'FAIL'} "
                     f"| {r['escalated']} | {r['blocked'] or ''} | {r['tools']} | {r['failures']} |")
    (OUT / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    load_dotenv()
    write(run())
