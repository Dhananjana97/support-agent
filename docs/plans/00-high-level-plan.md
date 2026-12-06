# NovaMart Support Agent — High-Level Plan

**Spec:** [docs/REQUIREMENTS.md](../REQUIREMENTS.md) (final, 2026-12-06). Every decision referenced here (D-n) is recorded there.

**Detailed plans:** [01-m1-plan.md](01-m1-plan.md) · [02-m2-plan.md](02-m2-plan.md)

## Goal

A Microsoft Foundry customer support agent for NovaMart that answers returns, warranty and shipping questions from the three policy documents (with sources), checks order status only for the customer who placed the order, escalates to a human when needed, resists misuse and prompt injection, and is honestly evaluated.

## Architecture in one picture

```mermaid
flowchart LR
    subgraph Docker["docker compose (your machine)"]
        CLI["cli<br/>(M1)"]
        EVAL["eval<br/>(M1)"]
        TEST["tests<br/>(M1)"]
        API["api — FastAPI<br/>(M2)"]
        UI["ui — Chainlit<br/>(M2)"]
        CORE["domain<br/>models · rules · ports · services"]
        ADP["data<br/>JSON orders · sessions · JSONL · Foundry gateway"]
        DATA[("Test_Candidate_Pack/<br/>orders.json + policy docs")]
        LOG[("escalations.log")]
    end
    AZ["~/.azure<br/>(az login, mounted)"]
    subgraph Foundry["Foundry project proj-cand13"]
        AG["Agent novamart-support-agent<br/>gpt-5-mini"]
        VS[("Vector store")]
        CONV["Conversations / responses"]
    end
    CLI --> CORE
    EVAL --> CORE
    TEST --> CORE
    UI -->|HTTP| API --> CORE
    ADP -. implements ports .-> CORE
    ADP --> DATA
    ADP --> LOG
    AZ -. token .-> ADP
    ADP <-->|"responses · function_call ·<br/>function_call_output"| CONV
    AG --- VS
    AG --- CONV
```

## Code architecture

Clean Architecture with three layers (D-23): **domain** — models, rules, **ports** (`domain/ports.py`: `OrderRepository`, `SessionStore`, `EventSink`, `AgentGateway`) and **services** (`SupportService`, tools), depending only on the ports; **data** — implements the ports (JSON orders, in-memory/SQLite sessions, JSONL logs, Foundry); **presentation** — CLI, setup command, API (M2). `bootstrap.py` wires them. A database later = one new data class (D-24).

## Milestones

### M1 — Full required scope (time box: 2.5 h, D-19)

Everything the brief scores, plus the stretch task, running in containers.

| Phase | What | Brief task | Guide time |
|---|---|---|---|
| 0 | Repo, uv, Docker + compose with Azure CLI auth, config, live smoke test, SDK spike | — | 25 min |
| 1 | System prompt, domain + ports, Foundry gateway adapter, SupportService, terminal chat | 1 | 25 min |
| 2 | Vector store, file search, source citations | 2 | 20 min |
| 3 | Order lookup tool, `list_my_orders`, email binding, multi-turn on one conversation | 3 + stretch | 30 min |
| 4 | Escalation tool + code backup rules | 4 | 20 min |
| 5 | Guardrails: per-conversation strike counter (D-25), limits, prompt hardening, content filters / Prompt Shields | 5 | 15 min |
| 6 | Evaluation: cases, script, results table, token usage | 6 | 20 min |
| 7 | README, cost estimate, screenshots, deliverables, final push | 7 | 10 min |
| 8 | *Optional:* refusal logging (FR-10.5) | — | if time |

Sum of guide times: 165 min — about 15 min over the brief's 2.5 h, from Docker setup, the clean-architecture structure and the required strike counter. Phase 8 is only done if time is left.

**M1 is done when:** all FR-1 to FR-9 and FR-10.1–10.4 pass, the eval table exists with an honest pass rate, the brief's deliverables checklist (§7 of the spec) is complete, and every run happens through `docker compose`.

### M2 — UI and polish (no time box)

Starts only after M1 is done and pushed.

| Phase | What | Spec |
|---|---|---|
| 1 | FastAPI entrypoint over the same `SupportService`, per-conversation rate limit | FR-8.2, FR-10.3 |
| 2 | `SqliteSessionStore` adapter swapped in via `bootstrap.py` | FR-8.4, D-20, D-24 |
| 3 | Structured JSON logging | D-20 |
| 4 | Streaming: gateway port + adapter, `SupportService.ask_stream`, SSE endpoint | D-10, D-20 |
| 5 | Chainlit UI with sources and "escalated" badge | FR-8.3, D-20 |
| 6 | Compose services `api` + `ui`, README update, re-run eval | C-11 |

**M2 is done when:** a customer can chat in Chainlit at `localhost:8000`, see streamed replies with sources, sessions survive an API restart, logs are JSON, and the M1 eval still passes.

## Ways of working

- **Tests:** pytest (D-16). Unit tests run offline with fakes; integration tests hit the live Foundry project and run only with `-m integration`. All run in containers (D-18).
- **Source control:** private repo `github.com/Dhananjana97/support-agent` (D-14). Commit after every task; push at the end of every phase.
- **Prompt changes:** every change to `prompts/system.md` gets a line in `docs/prompt-changelog.md` (what failed → what changed). This is the debrief story.
- **Decisions:** any choice not already in the spec is raised with Sachintha before acting.

## Risks

| Risk | Impact | Mitigation |
|---|---|---|
| v2 SDK details differ from samples (e.g. function outputs with `conversation`) | Phase 3 stalls | Phase 0 spike checks it live before building on it |
| File search results (chunks) not returned | FR-6.8 / 6.9 can't run | Conditional in spec; FR-6.13 README note |
| Deployment capacity 20 rate-limits eval | Eval errors | Eval runs cases one by one with retry and backoff |
| Mounted `~/.azure` written as root | Host token cache broken | Containers run as the host UID/GID |
| Content filters not changeable with exam account | FR-5.1 unverifiable | Screenshot what is set; state it in README |
| 2.5 h overrun (plan is ~165 min) | Unfinished deliverables | Phase order puts scored tasks first; Phase 8 optional |
