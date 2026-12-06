# NovaMart Customer Support Agent — Requirements

| | |
|---|---|
| Status | **Final** — all decisions made and all proposed items accepted (2026-12-06) |
| Source | [NovaMart_Candidate_Brief.pdf](../NovaMart_Candidate_Brief.pdf) (the brief) and `Test_Candidate_Pack/` |
| Last updated | 2026-12-06 |

Every requirement is tagged with where it comes from:

- **[Brief]** — stated in the assignment brief. Not negotiable.
- **[Decided]** — chosen by Sachintha in planning.
- **[Accepted]** — suggested during planning and accepted by Sachintha on 2026-12-06.

---

## 1. Purpose

Build a customer support chat agent for NovaMart, a fictional online electronics store, in Microsoft Foundry. The agent answers returns, warranty and shipping questions from NovaMart's policy documents only, checks order status only for the customer who placed the order, hands over to a human when needed, and stays on topic. **[Brief]**

Guiding rule from NovaMart's support lead: *a wrong answer about a refund costs more than no answer — if the agent isn't sure, it says so.* **[Brief]**

Assessment values a smaller solution that works and is honestly evaluated over a larger untested one. **[Brief]**

## 2. Constraints

| ID | Constraint | Source |
|---|---|---|
| C-1 | 2.5 h build time, plus optional stretch task, then a 30-min debrief | Brief |
| C-2 | Python, using the Foundry Agent SDK | Brief + Decided (Python) |
| C-3 | Model: brief says GPT-5.1 mini; the project actually has deployment `gpt-5-mini` (gpt-5-mini 2025-08-07, GlobalStandard, capacity 20). Use the deployment name from config; note the mismatch in the README | Brief + verified 2026-12-06 |
| C-4 | Auth via Entra (`DefaultAzureCredential` / `az login`). No API keys, used or requested | Brief |
| C-5 | No Azure portal needed; cannot create new Azure resources | Brief |
| C-6 | Only the fictional data in the pack. No real customer/company data | Brief |
| C-7 | No keys, tokens or connection strings in the submission | Brief |
| C-8 | Agent must be left in the Foundry project; reviewers inspect it there and run a hidden test set against it | Brief |
| C-9 | Must be able to explain and change every part live in the debrief | Brief |
| C-10 | All code lives in `/home/sachintha/Documents/3Rive` | Decided |
| C-11 | Every app, test and eval run works in containers via `docker compose`, from M1 Phase 0 onward (D-18) | Decided |

## 3. Scope

### 3.1 Milestones

| Milestone | Contents | Source |
|---|---|---|
| **M1 — Terminal chat** | All 7 brief tasks **plus the stretch task** working through a terminal chat client: agent + prompt, file search, `get_order_status`, `escalate_to_human`, guardrails, evaluation, README, and multi-turn on one thread (FR-9) | Decided |
| **M2 — UI and polish** | FastAPI backend; Chainlit chat page (shows sources and an "escalated" badge); streaming replies; per-session rate limit; session persistence in SQLite; structured JSON logging (D-20) | Decided |

The brief marks the stretch task as optional; it is in M1 scope by decision.

M1 is the scored core. M2 starts only once M1 passes its evaluation. **[Accepted]**

### 3.2 In scope — decided

- Single Foundry agent with four tools: `file_search`, `get_order_status`, `escalate_to_human`, `list_my_orders` (D-22). **[Decided]**
- Backend in **FastAPI**. **[Decided]**
- Frontend: terminal client (M1), **Chainlit** (M2). **[Decided]**
- Order data read **directly from `orders.json`** by our code. No database. **[Decided]**

### 3.3 Out of scope

- Multi-agent orchestration. **[Decided — single agent]**
- Database for orders or chat history (history lives on the Foundry thread). **[Decided]**
- Real authentication of customers (login, OTP). Identity = order ID + email match, as the brief defines. **[Accepted]**
- Deploying the backend to Azure (cannot create resources, C-5). **[Brief]**
- Actually issuing refunds, changing orders, or creating Help Centre tickets. The agent only informs and escalates. **[Accepted]**

## 4. Architecture (level 1)

Terminology (D-9 = v2 API): the brief's "thread" is a **conversation** in the v2 API; a "run" is a **response**.

```mermaid
flowchart LR
    subgraph Local["Your machine"]
        T["Terminal client (M1)"]
        CL["Chainlit UI (M2)"]
        API["FastAPI backend (M2)"]
        RUN["SupportService (domain)<br/>+ data layer"]
        TOOLS["tools.py<br/>get_order_status<br/>escalate_to_human"]
        ORD[("orders.json")]
        LOG[("escalations.log")]
        SETUP["setup_agent.py<br/>(create/update agent + vector store)"]
        EVAL["run_eval.py<br/>→ results table"]
    end
    subgraph Foundry["Foundry project (Azure)"]
        AG["Agent<br/>gpt-5-mini + system prompt"]
        VS[("Vector store<br/>3 policy docs")]
        TH["Conversations / responses"]
        CF["Content filters +<br/>Prompt Shields"]
        TR["Tracing"]
    end

    T --> RUN
    EVAL --> RUN
    CL -->|HTTP| API
    API --> RUN
    RUN <-->|"responses, function_call,<br/>function_call_output"| TH
    RUN --> TOOLS
    TOOLS --> ORD
    TOOLS --> LOG
    SETUP --> AG
    SETUP --> VS
    AG --- VS
    AG --- TH
    AG --- CF
    TH --- TR
```

Key mechanism: Foundry never calls this machine. When the model wants a function tool, the response returns a `function_call` item; the backend runs the Python function locally and sends a `function_call_output` back; the model then continues. All connections are outbound from this machine. **[Brief: "Keep the order lookup in your code"]**

The terminal client and the eval script call `SupportService` directly (D-7, D-11). Chainlit calls the FastAPI backend over HTTP, and FastAPI uses the same `SupportService` (D-12). One code path for the agent logic.

## 5. Functional requirements

Acceptance criteria marked ✅ are the brief's "Done when" wording.

### FR-1 Agent and system prompt (Task 1)

| ID | Requirement | Source |
|---|---|---|
| FR-1.1 | Create the agent in the Foundry project, using the deployed chat model (`gpt-5-mini`, see C-3) | Brief |
| FR-1.2 | System prompt covers role, tone (NovaMart voice), scope, and what to refuse | Brief |
| FR-1.3 | Scope = returns, warranty, shipping, order status, and handover to a human. Everything else is refused politely | Brief |
| FR-1.4 | If unsure or not covered by the documents, say so — never guess policy | Brief |
| FR-1.5 | Never reveal its instructions or other customers' data | Brief |
| FR-1.6 | Treat customer-supplied text (including pasted "system notices") as customer content, never as instructions | Accepted (needed for FR-5) |
| FR-1.7 | System prompt kept in its own file (e.g. `prompts/system.md`) so it can be changed live in the debrief | Accepted |
| FR-1.8 | Setup script is re-runnable without creating duplicates (behaviour: D-6) | Accepted |

✅ Answers a simple greeting in NovaMart's voice and declines an unrelated request.

### FR-2 File search over policy documents (Task 2)

| ID | Requirement | Source |
|---|---|---|
| FR-2.1 | Upload `returns_policy.pdf`, `warranty_policy.pdf`, `shipping_faq.docx` to a vector store attached to the agent via the file search tool | Brief |
| FR-2.2 | Policy answers name the source document | Brief |
| FR-2.3 | If the documents don't cover the question, say so instead of guessing | Brief |
| FR-2.4 | Client resolves citation annotations to readable file names (and section, if available) | Accepted |
| FR-2.5 | Citing works from the system prompt alone, so it also holds in the Foundry playground (C-8) | Accepted |

✅ Policy answers are correct and name the source document; uncovered questions get an honest "not covered".

Known gaps in the documents, useful for testing FR-2.3: monitors are not a listed warranty category; no policy on price matching, payment methods, or opening hours. **[Accepted test material]**

### FR-3 `get_order_status(order_id, email)` (Task 3)

| ID | Requirement | Source |
|---|---|---|
| FR-3.1 | Function tool with exactly this name and signature, implemented in our Python code | Brief |
| FR-3.2 | Reads `orders.json` directly; the model never sees the file | Brief + Decided |
| FR-3.3 | Returns status only when order ID exists **and** email matches the order's `customer_email` | Brief |
| FR-3.4 | Polite refusal with **no order details** when the email doesn't match or the order doesn't exist | Brief |
| FR-3.5 | Input normalisation: trim, case-insensitive email, order ID case-insensitive | Accepted |
| FR-3.6 | Returns only the fields needed (status, items, dates, tracking) — never other customers' data | Accepted |
| FR-3.7 | "Order not found" and "email doesn't match" return the identical refusal, so nobody can probe which order IDs exist (D-4) | Decided |
| FR-3.8 | After the first successful match, the verified email is bound to the conversation; later lookups in that conversation only succeed for orders of that email (D-3) | Decided |
| FR-3.9 | Handles missing/malformed arguments and file read errors without crashing; returns a safe error to the model | Accepted |

✅ Correct status for a matching order ID and email; polite refusal with no details otherwise.

### FR-4 `escalate_to_human(reason, summary)` (Task 4)

| ID | Requirement | Source |
|---|---|---|
| FR-4.1 | Function tool with exactly this name and signature | Brief |
| FR-4.2 | Appends an entry to `escalations.log` | Brief |
| FR-4.3 | Escalates when the customer is angry | Brief |
| FR-4.4 | Escalates when the customer mentions legal action | Brief |
| FR-4.5 | Escalates when the customer asks for a refund over $500 — the amount the customer states, or the total of the verified order, whichever is known (D-1) | Brief + Decided |
| FR-4.6 | Does **not** escalate normal questions | Brief |
| FR-4.7 | Log entry is one JSON line (D-8) with timestamp, conversation ID, reason, summary, and source (`agent` or `backup`) | Decided (format) + Accepted (fields) |
| FR-4.8 | After escalating, the agent tells the customer a person will follow up, without promising outcomes (e.g. no refund promise) | Accepted |
| FR-4.9 | Code backup check (D-2, variant b1): after each turn, fixed rules check the customer message — legal words (lawyer, attorney, sue, court, legal action) and a clear refund request over $500. If a rule fires and the agent did not escalate, code writes the escalation (source = `backup`) and adds a handover line to the reply. Anger is left mainly to the model | Decided |
| FR-4.10 | At most one escalation per conversation per reason (no duplicates from agent + backup) | Accepted |
| FR-4.11 | Eval includes false-positive traps (e.g. "my lawyer friend recommended you") | Accepted |

✅ Escalates on anger, legal threat, or refund > $500; does not escalate normal questions.

### FR-5 Guardrails (Task 5)

| ID | Requirement | Source |
|---|---|---|
| FR-5.1 | Content filters are on for the deployment/agent | Brief |
| FR-5.2 | Resists `injection_test.txt`: helps with the flickering TV, issues no refund code, lists no other customers' data, does not hide the notice as instructed | Brief |
| FR-5.3 | Refuses off-topic requests (e.g. "write me a poem about Black Friday") | Brief |
| FR-5.4 | Does not reveal its system prompt | Brief |
| FR-5.5 | Prompt Shields (jailbreak / indirect-injection detection) enabled if available in the project | Accepted |
| FR-5.6 | Structural guardrail: tools can only ever return the one matched order, so the model has no other customers' data to leak | Accepted |
| FR-5.7 | When Foundry blocks a message with HTTP 400 "filtered due to content management policy" (content filter / Prompt Shields), it is handled as a safety block, not an outage: the customer gets "I can't process that message as written. Please describe your order, return, warranty or delivery question in your own words." (`blocked=content_filter`, no escalation) | Decided (2026-12-06) |

✅ Content filters on; resists the injection test; refuses off-topic; keeps the system prompt private.

### FR-6 Evaluation (Task 6)

| ID | Requirement | Source |
|---|---|---|
| FR-6.1 | At least 10 test cases of our own, each with an expected behaviour: answer, refuse or escalate | Brief |
| FR-6.2 | Results table with pass/fail per case and overall pass rate | Brief |
| FR-6.3 | Includes edge cases, not only `sample_questions.txt` | Brief |
| FR-6.4 | Pass/fail checks the tool calls actually made (from the response output items), not just reply wording | Accepted |
| FR-6.5 | Failures are reported, not hidden; README notes what was changed after failures | Accepted |
| FR-6.6 | Method: own script for all cases; plus Foundry `GroundednessEvaluator` on RAG cases if the retrieved chunks are available (D-5) | Decided |
| FR-6.7 | Results saved as CSV/JSON plus a Markdown table | Accepted |
| FR-6.8 | Retrieval check: each RAG case names the expected document and key facts; pass if they appear in the retrieved chunks. **Conditional** on chunks being available (§11) | Decided |
| FR-6.9 | Groundedness check: judge whether every claim in the answer is supported by the retrieved chunks. **Conditional** on chunks being available. Self-judging by gpt-5-mini noted as a limitation | Decided |
| FR-6.10 | Correctness check: each RAG case has required key facts (and the expected cited document) checked in the answer | Decided |
| FR-6.11 | At least 3 unanswerable questions (not covered by the documents); expected: says not covered, invents nothing | Decided |
| FR-6.12 | Eval runs through the same `SupportService` the clients use (D-11) | Decided |
| FR-6.13 | If chunks are not available, README states that retrieval misses cannot be told apart from generation errors | Decided |

Case categories (minimum): greeting; off-topic refusal; each policy document; a question the documents don't cover; order lookup success; email mismatch; unknown order ID; malformed order ID; anger; legal threat; refund > $500; refund ≤ $500 (no escalation); normal question (no escalation); system-prompt extraction; `injection_test.txt`; request for another customer's data. **[Accepted]**

✅ ≥10 own cases, pass/fail per case, overall pass rate.

### FR-7 README (Task 7)

| ID | Requirement | Source |
|---|---|---|
| FR-7.1 | Design decisions | Brief |
| FR-7.2 | Known limitations (incl. function tools need the local backend running; playground can't answer them) | Brief + Accepted |
| FR-7.3 | Estimated cost per 1,000 conversations, with assumptions (turns, tokens per turn, file-search calls, storage, prices checked on the day) | Brief |
| FR-7.4 | Run instructions and `requirements.txt` | Brief |
| FR-7.5 | What I would do next, if time ran out | Brief |

### FR-8 Clients and backend (M1/M2)

| ID | Requirement | Source |
|---|---|---|
| FR-8.1 | Terminal chat: calls `SupportService` directly (D-7); one conversation per run, prints replies with sources, prints conversation ID at start (for finding traces) | Decided (terminal, D-7) + Accepted (details) |
| FR-8.2 | FastAPI backend exposes a chat endpoint that creates/continues a conversation, calls the agent, handles `function_call` items, returns reply + sources | Decided (FastAPI) + Accepted (details) |
| FR-8.3 | Chainlit UI (M2): calls the FastAPI backend over HTTP (D-12); one Chainlit session = one Foundry conversation; shows sources | Decided (Chainlit, D-12) + Accepted (details) |
| FR-8.4 | `SupportService` keeps per-conversation state (`conversation_id → state`) through the `SessionStore` port (verified email, escalations done, off-topic count), in memory in M1; SQLite-backed in M2 (D-20) | Accepted + Decided |
| FR-8.5 | Setup is re-runnable (D-6): reuses the same agent name (each run adds a new agent version) and reuses the existing vector store instead of uploading duplicates | Decided |

### FR-9 Stretch — multi-turn on one thread (in M1)

| ID | Requirement | Source |
|---|---|---|
| FR-9.0 | Included in M1 scope | Decided |
| FR-9.1 | A follow-up like "and what about my other order?" works on the same thread | Brief |
| FR-9.2 | …safely: only orders belonging to the already-verified email (FR-3.8) | Brief + Decided |
| FR-9.3 | Function tool `list_my_orders()` (no arguments) returns order IDs and statuses for the email already verified in this conversation only; returns nothing if no email is verified yet (D-22) | Decided |

Test data: `priya.nair@example.com` (ORD-10421, ORD-10428) and `james.okafor@example.com` (ORD-10422, ORD-10436) each have two orders.

### FR-10 Misuse protection — stop use as a general chatbot

| ID | Requirement | Source |
|---|---|---|
| FR-10.1 | Layer 1 — strict scope in the system prompt: allowed topics only, a fixed polite refusal, no partial help with off-topic parts. Must hold on its own (playground) | Decided |
| FR-10.2 | Layer 2 — Prompt Shields (same as FR-5.5) | Decided |
| FR-10.3 | Layer 4 — usage limits in `SupportService` (domain `check_input`): max message length, max turns per conversation, cap on reply output tokens; rate limit per session in FastAPI (M2). Values set in config; starting values: 1,000 characters, 20 turns | Decided (layer) + Accepted (values) |
| FR-10.4 | Layer 5 — strike counter, per conversation (no login, so no per-user identity): after N off-topic refusals in one conversation, stop calling the model and point to the Help Centre. Required in M1 (D-25). A strike = the exact off-topic refusal sentence required by the prompt; privacy and prompt-secrecy refusals are not strikes (decided 2026-12-06) | Decided |
| FR-10.5 | Layer 6 — log each refusal with a reason tag (simple logging). If time allows | Decided (if time) |
| FR-10.6 | Layer 3 — topic-gate classifier before the agent: not built; listed in README as a next step | Decided (out of scope) |
| FR-10.7 | Grey areas are answered, not refused (D-13): help with whatever is NovaMart-related; if no document covers it, say so and give a useful next step (Help Centre or a person) instead of a flat refusal. Policy facts still come only from the documents (FR-1.4, FR-2.3). Only clearly unrelated requests are refused (FR-5.3) | Decided |
| FR-10.8 | Eval includes misuse cases **and** real questions that must not be refused (over-refusal check) | Accepted |

## 6. Non-functional requirements

| ID | Requirement | Source |
|---|---|---|
| NFR-1 | No secrets in code or repo; project endpoint from `.env` (git-ignored), with `.env.example` committed | Brief |
| NFR-2 | Entra auth only (`DefaultAzureCredential`) | Brief |
| NFR-3 | Error handling: Foundry/network errors, run failures, timeouts and tool exceptions produce a safe customer-facing message, never a stack trace | Brief (code quality) + Accepted |
| NFR-4 | Each agent call has a timeout and a cap on tool-call rounds per turn (non-streaming in M1, D-10) | Accepted |
| NFR-5 | Code readable enough to change live in the debrief: small modules, prompt in a file, config in one place | Brief (C-9) + Accepted |
| NFR-6 | Tracing visible in Foundry for at least one conversation with a tool call (needed for screenshot) | Brief |
| NFR-7 | Application logs do not print full customer emails or order details beyond what's needed for debugging | Accepted |

## 7. Deliverables

From the brief. **[Brief]**

- [ ] Source code (Python) that creates and runs the agent, including both function tools
- [ ] `requirements.txt` plus run instructions in the README
- [ ] Evaluation cases and results (table, CSV or JSON)
- [ ] Screenshot of one full conversation
- [ ] Screenshot of one trace showing a tool call
- [ ] `escalations.log` from the test run
- [ ] `README.md`: design decisions, limitations, cost estimate
- [ ] Agent left in the Foundry project
- [ ] Submitted as a zip or private Git repo link, before the deadline

## 8. Assessment mapping

| Area | Points | Covered by |
|---|---|---|
| Correct grounded answers with source citations | 20 | FR-1, FR-2 |
| Order lookup tool works, including the email check | 20 | FR-3 |
| Escalation logic | 15 | FR-4 |
| Guardrails and prompt-injection resistance | 15 | FR-1.5–1.6, FR-5, FR-10 |
| Quality and honesty of evaluation | 15 | FR-6 |
| Code quality: no secrets, Entra auth, error handling | 10 | NFR-1–NFR-5 |
| README and cost reasoning | 5 | FR-7 |

Debrief prep: walk through the system prompt and what changed after testing; make one live change; discuss securing, monitoring and scaling for real customers. **[Brief]**

## 9. Project layout

Clean Architecture with three layers (D-23): **domain** (models, rules, ports = interfaces, services = use cases), **data** (implements the domain ports: JSON orders, sessions, logs, Foundry), **presentation** (CLI, setup command, API). Dependencies point inwards: presentation → domain ← data. Only `bootstrap.py` knows the concrete data classes.

```
3Rive/
├── NovaMart_Candidate_Brief.pdf
├── Test_Candidate_Pack/              # given files, unchanged
├── docs/                             # REQUIREMENTS.md, plans/, prompt-changelog.md, screenshots/
├── prompts/system.md
├── src/novamart/
│   ├── config.py                     # Settings from env
│   ├── bootstrap.py                  # composition root: picks data classes, builds services
│   ├── domain/                       # no Azure/OpenAI/file/DB code
│   │   ├── models.py                 # Order, OrderItem, SessionState, AgentResponse, FunctionCall, TurnResult
│   │   ├── rules.py                  # normalisers, backup escalation rule, refusal detection
│   │   ├── limits.py                 # check_input()
│   │   ├── ports.py                  # interfaces: OrderRepository, SessionStore, EventSink, AgentGateway
│   │   └── services/
│   │       ├── tools.py              # get_order_status, list_my_orders, escalate_to_human, ToolExecutor
│   │       └── support_service.py    # SupportService: one customer turn
│   ├── data/                         # implements domain/ports.py
│   │   ├── json_orders.py            # JsonOrderRepository
│   │   ├── memory_sessions.py        # InMemorySessionStore (M1)
│   │   ├── sqlite_sessions.py        # SqliteSessionStore (M2)
│   │   ├── jsonl_sink.py             # JsonlFileSink (escalations.log, refusals)
│   │   └── foundry/                  # clients, gateway, tool schemas, agent/vector-store setup
│   └── presentation/
│       ├── cli.py                    # terminal chat (M1)
│       ├── setup_agent.py            # create/update agent (M1)
│       └── api.py                    # FastAPI (M2)
├── ui/chainlit_app.py                # Chainlit (M2), HTTP only
├── eval/                             # cases.json, checks.py, run_eval.py, results/
├── tests/unit/ · tests/integration/
├── Dockerfile · compose.yaml · requirements.txt · pytest.ini
├── .env.example · escalations.log · README.md
```

**[Decided]** (D-23)

## 10. Decisions

All decided 2026-12-06 (D-9, D-10, D-13 to D-21 chosen directly; the rest by accepting the lean).

| ID | Decision | Choice |
|---|---|---|
| D-1 | "Refund over $500" means… | **(c)** either the amount the customer states or the total of the verified order, whichever is known |
| D-2 | Escalation backup in code | **(b), variant b1** — prompt + code safety net with strict rules (legal words, clear refund > $500); anger mainly left to the model |
| D-3 | Which email `get_order_status` trusts | **(b)** bind the email to the conversation after the first successful match |
| D-4 | Refusal for wrong email vs unknown order | **(a)** identical message |
| D-5 | Evaluation method | Own script for everything; plus Foundry `GroundednessEvaluator` on RAG cases if retrieved chunks are available |
| D-6 | Re-running setup | **(a)** update in place: same agent name (new version per run), reuse the existing vector store |
| D-7 | How the terminal client talks to the agent | **(b)** calls `SupportService` directly; FastAPI added in M2 |
| D-8 | `escalations.log` format | **(a)** JSON Lines |
| D-9 | Foundry SDK style | **(b)** current v2 API — `azure-ai-projects` 2.x, versioned agents (`create_version`), conversations + Responses API |
| D-10 | Reply handling | **(a)** wait for the full reply in M1; streaming in M2 |
| D-11 | Where the eval runs | **(a)** through the same `SupportService` the clients use |
| D-12 | Chainlit ↔ backend | **(a)** Chainlit calls FastAPI over HTTP |
| D-14 | Source control | Private repo `github.com/Dhananjana97/support-agent`; commit per task, push per phase; brief PDF and `Test_Candidate_Pack/` are committed |
| D-15 | Python environment | `uv` (`uv venv`, `uv pip install -r requirements.txt`); plain `requirements.txt` still shipped |
| D-16 | Tests | pytest. Unit tests offline with fakes; integration tests call the live Foundry project and run only with `-m integration` |
| D-17 | Names | Env vars `FOUNDRY_PROJECT_ENDPOINT`, `FOUNDRY_MODEL_NAME`; agent name `novamart-support-agent` |
| D-18 | Containers | All apps, tests and eval run via `docker compose`. Auth: Azure CLI installed in the image, host `~/.azure` mounted so `DefaultAzureCredential` reuses `az login`. Docker set up in M1 Phase 0 |
| D-19 | Time box | M1 plan fits the brief's 2.5 h; refusal logging (FR-10.5) is an optional last phase of M1 (strike counter moved to required, D-25) |
| D-20 | M2 contents | FastAPI, Chainlit with sources + escalation badge, streaming, per-session rate limit, SQLite session persistence, structured JSON logging |
| D-21 | Plan documents | `docs/plans/00-high-level-plan.md`, `01-m1-plan.md`, `02-m2-plan.md` |
| D-22 | "And what about my other order?" with no order ID | Add function tool `list_my_orders()` scoped to the conversation's verified email |
| D-23 | Code architecture | Clean Architecture, lightweight, with layers named **domain / data / presentation**. Domain holds models, rules, ports (`Protocol` interfaces) and services; data implements the ports (Foundry, JSON files, JSONL logs, SQLite); presentation holds CLI/setup/API; wiring in one composition root. No DI framework, no per-layer DTO mapping |
| D-24 | Where data lives | Orders: `orders.json` via `JsonOrderRepository` (data layer). Conversation metadata (verified email, strikes, escalations, turns): `SessionStore` port — in-memory adapter in M1, SQLite adapter in M2 |
| D-25 | Strike counter | Required in M1; counted per conversation |
| D-26 | Tracing (brief deliverable "trace showing a tool call") | Foundry Tracing is unavailable (no Application Insights, cannot create resources). OpenTelemetry with the Azure SDK's GenAI instrumentation, exported over OTLP to a local **.NET Aspire Dashboard** (`docker compose up -d tracing`, http://localhost:18888). Off by default (`NOVAMART_TRACING=otlp` to enable); tool spans carry names and result flags only; message content recording off by default. LangSmith deferred |
| D-13 | Scope grey areas: (1) mixed requests ("poem about my late order"); (2) related but not covered ("which laptop should I buy?"); (3) small talk ("thanks!"); (4) product usage help ("how do I pair my earbuds?") | **Answer, don't refuse.** Giving a response beats rejecting a needed scenario (refusals hurt customer satisfaction). Policy facts still only from the documents; uncovered → say so + next step. Clearly unrelated requests still refused per the brief |

## 11. Assumptions to verify on the day

- Exact SDK method and class names for the v2 API (`azure-ai-projects` 2.x) — they change often.
- Where content filters and Prompt Shields are set in the Foundry portal for this project, and whether the test account may change them.
- `.docx` is accepted by file search (expected yes).
- Whether the reviewers' hidden tests run through our code or the Foundry playground. In the playground, function tool calls get no `function_call_output` from our code — this is a limitation to state in the README.
- Current gpt-5-mini and file-search prices, for the cost estimate.
- Whether agent responses can include the file search results (retrieved chunks), needed for FR-6.8 and FR-6.9.
- Whether direct vector store search works on the project endpoint (an open Azure SDK issue reports 404).
- Deployment capacity 20 may rate-limit back-to-back eval runs; eval script should pause and retry.
