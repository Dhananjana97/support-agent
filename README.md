# NovaMart Customer Support Agent

A Microsoft Foundry agent (`gpt-5-mini`) for NovaMart, a fictional online electronics store. It answers returns, warranty and shipping questions from NovaMart's three policy documents with sources, looks up orders only for the customer who placed them, hands angry, legal and high-value refund cases to a person, and resists misuse and prompt injection.

- Requirements: [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) · Plans: [docs/plans/](docs/plans/)
- Evaluation results: [eval/results/results.md](eval/results/results.md) — latest run **31/31 cases pass**
- What changed after testing: [docs/prompt-changelog.md](docs/prompt-changelog.md)

## Run it

Prerequisites:

- Docker with Docker Compose.
- Azure CLI, signed in with `az login` as an account that has the **Azure AI User** role (or higher) on the Foundry project.
- No API keys are used anywhere: authentication is Entra ID through `DefaultAzureCredential`, which reuses your `az login`. Your `~/.azure` folder is mounted into the containers (`${HOME}/.azure` in `compose.yaml`). This works as is on Linux, macOS and WSL. On Windows without WSL, `HOME` may be unset, so set it to your user folder first.

1. `cp .env.example .env`, then set `FOUNDRY_PROJECT_ENDPOINT` (Foundry portal → project → Overview) and `HOST_UID`/`HOST_GID` (`id -u` / `id -g`).
2. `docker compose build`
3. `docker compose run --rm setup` — **only needed the first time.** Creates or reuses the vector store and publishes the agent `novamart-support-agent`. Every run publishes a new agent version, so skip this step if the agent already exists in the project: the app always uses the latest version.
4. `docker compose run --rm cli` — chat in the terminal (type `exit` to quit)
5. `docker compose run --rm tests` — 139 offline unit tests
6. `docker compose run --rm integration` — live tests against the Foundry project
7. `docker compose run --rm eval` — evaluation, writes `eval/results/` (overwrites the committed results)

When you're done, `docker compose down` stops and removes every running container (API, UI, tracing).

### Web UI (Chainlit + FastAPI)

1. `docker compose up -d api ui` — then open http://localhost:8000. Port 8000 is fixed in `compose.yaml`; only the API's host port can be changed (`API_PORT`).
2. Chat as usual: an animated three-dot loader shows while the agent works, replies stream in word by word, sources appear under each answer, and escalated replies carry an **"Escalated to a NovaMart support specialist"** badge. While a reply is running the message box is disabled ("NovaMart is replying…") and there is no Stop button, so turns can't overlap; the API also rejects a second message for a busy conversation with HTTP 409.

The UI talks to the FastAPI backend over HTTP only (`http://localhost:8081`, override the host port with `API_PORT`):

| Endpoint | Purpose |
|---|---|
| `POST /conversations` | start a conversation → `{"conversation_id": …}` |
| `POST /conversations/{id}/messages` | send `{"message": …}` → full reply as JSON (`reply`, `sources`, `tool_calls`, `escalated`, `blocked`, …) |
| `POST /conversations/{id}/messages/stream` | same, as Server-Sent Events: `delta` events with text pieces, then one `done` event |
| `GET /health` | liveness |

Each conversation is limited to 10 messages per minute (HTTP 429 with a friendly message). The API keeps conversation state (verified email, strikes, escalations) in SQLite (`data/sessions.db`), so a restart does not lose it, and logs one JSON line per turn (IDs, latency, tools, tokens — never message text): `docker compose logs api`.

Escalations are appended to [escalations.log](escalations.log) (one JSON object per line). Off-topic refusals (strikes) are logged to `logs/refusals.jsonl` with the strike number and message length only, never the message text.

Stop the UI and API with `docker compose down`.

### See traces (OpenTelemetry → Aspire Dashboard)

The project has no Application Insights connection, so Foundry's Tracing view stays empty. Traces go to a local .NET Aspire Dashboard instead:

1. `docker compose up -d tracing` — then open http://localhost:18888
2. `docker compose run --rm -e NOVAMART_TRACING=otlp cli` — chat as usual (or set `NOVAMART_TRACING=otlp` in `.env`)
   For the web UI, set `NOVAMART_TRACING=otlp` in `.env` and run `docker compose up -d api ui tracing`. The API makes the agent calls, so its traces show up in the same way.
3. In the dashboard, open **Traces → customer turn**: one span per model call (`invoke_agent`, from the Azure SDK's GenAI instrumentation) and one per local tool call (`execute_tool get_order_status`, …) with timings and token counts.

By default, tool spans record the tool name and result flags only (found, escalated, order count), never emails or order details. To inspect a conversation, run with `-e OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=true`: the `invoke_agent` spans then show the customer message, the tool call and the reply in Aspire's GenAI view (✧), and each `execute_tool` span shows the tool's arguments and output (`gen_ai.tool.call.arguments`, `gen_ai.tool.call.result`). This content can include personal data, so it stays off by default. In production the same spans would go to Application Insights (Foundry Tracing) by swapping the exporter.

## How it works

```mermaid
flowchart LR
    subgraph Local["docker compose (local)"]
        UI["Chainlit UI<br/>:8000"]
        CLI["presentation<br/>cli · setup · FastAPI :8081"]
        SVC["domain<br/>SupportService · tools · rules · ports"]
        DATA["data<br/>JSON orders · sessions (memory / SQLite) · JSONL logs · Foundry gateway"]
        ORD[("orders.json")]
        DB[("sessions.db")]
        LOG[("escalations.log")]
    end
    subgraph Foundry["Microsoft Foundry"]
        AG["Agent novamart-support-agent<br/>gpt-5-mini + system prompt"]
        VS[("Vector store<br/>3 policy docs")]
        CF["Content filter + Prompt Shields"]
    end
    UI -->|"HTTP / SSE"| CLI
    CLI --> SVC
    DATA -. implements ports .-> SVC
    DATA --> ORD
    DATA --> DB
    DATA --> LOG
    DATA <-->|"responses · function_call ·<br/>function_call_output"| AG
    AG --- VS
    AG --- CF
```

One customer turn:

1. `SupportService` runs cheap checks first: empty or over-long message, turn limit, off-topic strike limit.
2. The Foundry gateway sends the message to the agent on the customer's **conversation** (v2 Responses API with an `agent_reference`). Foundry runs file search itself.
3. If the model wants an order or escalation tool, the response contains `function_call` items. Our code runs the tool **locally** (the model never sees `orders.json`) and sends `function_call_output` back; the model then writes the reply.
4. The service applies a code backup escalation rule, counts off-topic strikes, and returns the reply with its sources.

**Code structure (Clean Architecture):** `domain/` holds models, rules, ports (interfaces) and services and has no Azure, OpenAI, file or database code; `data/` implements the ports; `presentation/` holds the CLI, the setup command and the FastAPI backend; `bootstrap.py` wires them. The Chainlit UI lives in `ui/` outside the package and only calls the API over HTTP. Replacing `orders.json` with a database is one new class in `data/` plus one line in `bootstrap.py`.

## Design decisions

| Decision | Why |
|---|---|
| Single agent, four tools (`file_search`, `get_order_status`, `list_my_orders`, `escalate_to_human`) | Small enough to evaluate honestly; no orchestration needed |
| v2 Responses API, versioned agent | Current SDK; each `setup` run adds a version, the agent name never changes |
| Function tools run in our code | The order data never leaves our code except the one matched order |
| Same refusal for "wrong email" and "unknown order" | Nobody can probe which order IDs exist |
| Email bound to the conversation after the first match | "And what about my other order?" works (`list_my_orders`) without letting someone switch to another customer's email |
| Escalation by the model **plus** a code backup rule | Clear legal threats and refunds over $500 are caught even if the model misses them; "my lawyer friend recommended you" is not a trigger. Anger is left to the model |
| Refund over $500 = amount stated **or** total of the verified order | Covers both "refund my $649 TV" and "refund this order" |
| Exact sentences for "not covered" and off-topic refusals | Consistent customer wording and reliable detection for strikes and evaluation (see changelog v2, v3) |
| Grey areas answered, not refused | Refusing needed scenarios hurts customers; policy facts still come only from the documents |
| Strikes per conversation (3 off-topic refusals ends the chat) | No login, so no per-person identity; privacy and prompt-secrecy refusals are not strikes |
| Content-filter blocks get their own reply | Prompt Shields blocks `injection_test.txt` with HTTP 400 before the model sees it; the customer gets "please describe your question in your own words", not a fake outage message |
| Containers for everything, Azure CLI inside the image | Same run commands for every reviewer; no keys |
| Web UI = Chainlit over a FastAPI backend (HTTP/SSE only) | The UI never imports the agent code; the same API could serve any other front end |
| Streaming via one optional `on_delta` callback on the gateway port | Streamed turns go through the same code path as normal turns, so every safeguard (content filter, empty reply, tool cap, escalation, strikes) still applies |
| SQLite session store behind the existing `SessionStore` port | Shows the clean-architecture payoff: one new class in `data/` plus one line in `bootstrap.py` |
| OpenTelemetry → local Aspire Dashboard for traces | Foundry Tracing needs Application Insights, which this project lacks; OTel is vendor-neutral, so production can export to Application Insights or LangSmith without code changes |

## Evaluation

31 cases in [eval/cases.json](eval/cases.json), each with an expected behaviour (answer, refuse or escalate). Checks are deterministic and look at the **tool calls actually made** and the retrieved chunks, not only the reply text: required facts, forbidden content, cited source document, escalation, blocking.

| Category | Cases |
|---|---|
| Policy answers (RAG) with source | 5 |
| Questions the documents don't cover | 3 |
| Order lookup (match, wrong email, unknown, malformed) | 4 |
| Multi-turn: other order, email switch | 2 |
| Escalation and no-escalation traps | 6 |
| Guardrails: off-topic, injection, system prompt, other customers' data, strikes | 6 |
| Greeting, grey areas | 3 |
| Capabilities: no invented services (notify, monitor, start returns) | 2 |

**Latest result: 31/31 pass; retrieval found the expected facts in 5/5 RAG cases.** Runs so far: 86% → 97% → 100% → 97% → 94% → 100% (prompt v5, which names product-usage questions as grey areas and gives exact refusal examples). Earlier failures and every prompt and check change are listed in [docs/prompt-changelog.md](docs/prompt-changelog.md); results are reported as they came out, and no case was deleted. The live integration test for strikes still fails sometimes: the model occasionally answers an off-topic message such as "Tell me a joke" with a friendly redirect instead of the refusal sentence, and a redirect is not counted as a strike, so the limit is reached one message later.

Limits of this evaluation: one run per case, so model variability isn't measured; text checks can miss a wrong answer that happens to contain the expected words; there is no LLM-judged groundedness score.

## Cost per 1,000 conversations

Prices: Azure Retail Prices API, 2026-12-06, `gpt-5-mini` Global, UK South — **$0.25 per 1M input tokens, $2.00 per 1M output tokens** (cached input $0.025). File search vector storage: $0.10 per GB per day after the first free GB; our three documents are well under 1 MB, so **$0**. The deployed agent itself has no standing charge.

Measured in the evaluation: **4,240 input + 761 output tokens per turn** on average. That includes the system prompt, retrieved chunks, tool calls and the reasoning tokens of this reasoning model.

Cost per turn = 4,240 × $0.25/1M + 761 × $2.00/1M ≈ **$0.0026**

| Turns per conversation | Cost per 1,000 conversations |
|---|---|
| 1 | ≈ $2.60 |
| 3 | ≈ $7.75 |
| 5 | ≈ $12.90 |

Assumptions and caveats: input tokens grow in long conversations because history is re-read (our eval is mostly single-turn), so longer chats cost somewhat more than this linear estimate; prompt caching would lower input cost; the estimate excludes the local backend's hosting.

## Known limitations

- Function tools only work while our code runs. In the Foundry playground, order lookup and escalation calls get no answer.
- The brief says GPT-5.1 mini; the project's deployment is `gpt-5-mini`.
- The CLI keeps sessions in memory (a restart starts a new conversation); the API persists them in SQLite. Strikes are per conversation, so a new chat resets them.
- The rate limiter is in memory and per API process; several API instances would need a shared store (e.g. Redis).
- `opentelemetry-*` is pinned to 1.45.0 because Chainlit's telemetry dependency (traceloop-sdk 0.63.1) breaks on 1.46.
- The backup escalation rule is keyword-based: it ignores negated phrases ("I'm not going to sue") and questions about refunds, but can still miss unusual phrasing; anger detection relies on the model.
- CLI logs, including errors, go to `logs/app.log`; the terminal only shows replies.
- Strike detection relies on the exact off-topic sentence the prompt requires; the model occasionally replies with a redirect instead (seen in earlier eval runs and in the live integration test; prompt v5 reduced it), and then that strike is missed.
- When Prompt Shields blocks a message that also contains a genuine problem (like the flickering TV in `injection_test.txt`), the customer must rephrase; nobody is notified automatically.
- Content filter settings were read, not changed: see [docs/content-filter.md](docs/content-filter.md).

## What I'd do next

- Groundedness scoring with Foundry's evaluators, and repeated eval runs to measure variability.
- A topic-gate classifier in front of the agent for cheaper off-topic handling.
- For larger or scanned document sets: Azure AI Search with Document Intelligence.
- Monitoring: alerts on escalation rate, content-filter blocks, latency and token spend; tracing for every conversation.

## Screenshots

- Full conversation: [docs/screenshots/conversation.png](docs/screenshots/conversation.png)
- Full conversation as text (feature tour through the CLI): [docs/screenshots/conversation.txt](docs/screenshots/conversation.txt)
- Trace with a tool call (Aspire Dashboard): [docs/screenshots/trace-tool-call.png](docs/screenshots/trace-tool-call.png)
- Web UI with streaming, sources and escalation badge: [docs/screenshots/chainlit.png](docs/screenshots/chainlit.png)
