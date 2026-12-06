# M2 — UI and Polish: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Put a FastAPI backend and a Chainlit chat UI in front of the M1 `SupportService`, with streamed replies, sources and an escalation badge, sessions that survive restarts (SQLite), per-conversation rate limiting and structured JSON logs — all via `docker compose`.

**Architecture:** Same domain / data / presentation layers as M1 (D-23). M2 adds: `SqliteSessionStore` in the **data** layer behind the existing `SessionStore` port (swapped in `bootstrap.py` only); streaming methods on the `AgentGateway` port (**domain**) and its Foundry class (**data**), used by `SupportService.ask_stream()`; a FastAPI app in **presentation** (`create_app(service)`) with JSON and Server-Sent-Events endpoints; a Chainlit UI that talks to the API over HTTP only (D-12).

**Tech Stack:** M1 stack + FastAPI, Uvicorn, Chainlit, httpx, `sqlite3` (stdlib).

**Spec:** [docs/REQUIREMENTS.md](../REQUIREMENTS.md) · Overview: [00-high-level-plan.md](00-high-level-plan.md) · Builds on: [01-m1-plan.md](01-m1-plan.md)

**Starts when:** M1 is complete, pushed, and its eval has been run.

## Status (2026-12-06)

| Item | State |
|---|---|
| Phases 1–6 | ✅ Done on branch `m2/ui-and-polish` |
| Final whole-branch review | ✅ No critical; Important #1–#3 fixed, #5 re-graded and fixed; 6 minors deferred |
| Post-review UI (Sachintha) | ✅ No Stop button, input disabled while replying, three-dot loader — verified in Chrome |
| Deviations | Streaming via `on_delta` callback (one code path), API port 8081, OTel pinned 1.45.0, SQLite lock — see ledger rulings in the final summary |

## Global Constraints

All M1 global constraints apply (including the dependency rule), plus:
- Chainlit calls the API only over HTTP; it never imports `novamart` (D-12).
- No customer message text in logs: IDs, counts, timings, tool names only (NFR-7).
- M1 CLI, tests and eval keep working unchanged.

## Defaults chosen in this plan — confirm on review

| Default | Value |
|---|---|
| API port / UI port | 8080 / 8000 |
| Rate limit per conversation | 10 messages per 60 seconds |
| SQLite path | `data/sessions.db` (git-ignored, bind-mounted), env `NOVAMART_SESSION_DB` |
| Streaming transport | Server-Sent Events (`text/event-stream`) |
| Escalation badge text | "Escalated to a NovaMart support specialist" |

## Review Focus

1. **API restarted mid-conversation** → next message keeps the verified email and strike count (Task 2.1, `test_state_survives_new_store`).
2. **Messages sent very fast** → 11th message in a minute gets HTTP 429 with a friendly text (Task 1.1, `test_rate_limit`).
3. **Stream breaks or Foundry errors mid-stream** → UI gets the safe error reply as a final event (Task 4.2, `test_stream_error_yields_safe_reply`).
4. **Tool call during streaming** → stream pauses, tool runs, stream continues; sources and escalation still reported (Task 4.2, `test_stream_with_tool_call`).
5. **Unknown conversation ID** → 404, never a fresh session (Task 1.1, `test_unknown_conversation_404`).

## File structure (new or changed)

```
src/novamart/
  domain/ports.py                       # + AgentGateway.respond_stream / submit_tool_outputs_stream
  domain/services/support_service.py    # + ask_stream(), turn log event
  config.py                             # + session_db_path
  bootstrap.py                          # chooses InMemory vs SQLite session store
  data/sqlite_sessions.py               # SqliteSessionStore
  data/foundry/gateway.py               # + streaming methods
  presentation/api.py                   # create_app(service, limiter)
  presentation/ratelimit.py             # SlidingWindowLimiter
  presentation/logging_setup.py         # JsonFormatter, configure_logging
ui/
  __init__.py  sse.py  chainlit_app.py
tests/unit/
  test_api.py  test_ratelimit.py  test_sqlite_sessions.py  test_logging.py  test_stream.py  test_ui_sse.py
tests/integration/test_api_live.py
compose.yaml  requirements.txt  .gitignore
```

---

## Phase 1 — FastAPI (presentation) with rate limiting

### Task 1.1: API and limiter

**Files:**
- Create: `src/novamart/presentation/ratelimit.py`, `src/novamart/presentation/api.py`
- Modify: `requirements.txt`
- Test: `tests/unit/test_ratelimit.py`, `tests/unit/test_api.py`

**Interfaces:**
- Consumes: `SupportService.start_conversation()`, `.ask()`, `.sessions.exists()`, `TurnResult`.
- Produces: `SlidingWindowLimiter(max_events, window_s, clock=time.monotonic)`, `.allow(key) -> bool`; `create_app(service, limiter=None) -> FastAPI` with `POST /conversations`, `POST /conversations/{cid}/messages`, `GET /health`; `to_public(result: TurnResult) -> dict`; `main_app() -> FastAPI` (uvicorn factory).

- [x] **Step 1: Add dependencies** — append to `requirements.txt`, then pin each to the version `uv pip install` resolves:

```
fastapi
uvicorn[standard]
httpx
chainlit
```

Run: `docker compose build`

- [x] **Step 2: Write the failing tests**

`tests/unit/test_ratelimit.py`:

```python
from novamart.presentation.ratelimit import SlidingWindowLimiter


def test_allows_up_to_limit_then_blocks():
    now = [0.0]
    limiter = SlidingWindowLimiter(2, 60, clock=lambda: now[0])
    assert limiter.allow("c") and limiter.allow("c")
    assert not limiter.allow("c")
    now[0] = 61
    assert limiter.allow("c")


def test_keys_independent():
    limiter = SlidingWindowLimiter(1, 60, clock=lambda: 0.0)
    assert limiter.allow("a") and limiter.allow("b")
```

`tests/unit/test_api.py`:

```python
from fastapi.testclient import TestClient

from novamart.data.memory_sessions import InMemorySessionStore
from novamart.domain.services.support_service import SupportService
from novamart.presentation.api import create_app
from novamart.presentation.ratelimit import SlidingWindowLimiter
from tests.fakes import FakeGateway, make_settings, reply_with


def _client(tmp_path, scripted, limiter=None):
    service = SupportService(FakeGateway(scripted), InMemorySessionStore(), make_settings(tmp_path))
    return TestClient(create_app(service, limiter))


def test_conversation_and_message(tmp_path):
    client = _client(tmp_path, [reply_with("Hello!", sources=["returns_policy.pdf"])])
    cid = client.post("/conversations").json()["conversation_id"]
    body = client.post(f"/conversations/{cid}/messages", json={"message": "Hi"}).json()
    assert body["reply"] == "Hello!" and body["sources"] == ["returns_policy.pdf"]
    assert "retrieved_chunks" not in body


def test_unknown_conversation_404(tmp_path):
    assert _client(tmp_path, []).post("/conversations/nope/messages", json={"message": "Hi"}).status_code == 404


def test_rate_limit(tmp_path):
    client = _client(tmp_path, [reply_with("ok")], limiter=SlidingWindowLimiter(1, 60, clock=lambda: 0.0))
    cid = client.post("/conversations").json()["conversation_id"]
    assert client.post(f"/conversations/{cid}/messages", json={"message": "a"}).status_code == 200
    blocked = client.post(f"/conversations/{cid}/messages", json={"message": "b"})
    assert blocked.status_code == 429 and "slow down" in blocked.json()["detail"].lower()


def test_health(tmp_path):
    assert _client(tmp_path, []).get("/health").json() == {"status": "ok"}
```

- [x] **Step 3: Run them to see them fail**

Run: `docker compose run --rm tests pytest tests/unit/test_ratelimit.py tests/unit/test_api.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'novamart.presentation.ratelimit'`

- [x] **Step 4: Implement `presentation/ratelimit.py`**

```python
"""In-memory sliding-window rate limiter, keyed per conversation."""
from __future__ import annotations

import time
from collections import defaultdict, deque


class SlidingWindowLimiter:
    def __init__(self, max_events: int, window_s: float, clock=time.monotonic) -> None:
        self.max_events = max_events
        self.window_s = window_s
        self.clock = clock
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = self.clock()
        events = self._events[key]
        while events and now - events[0] >= self.window_s:
            events.popleft()
        if len(events) >= self.max_events:
            return False
        events.append(now)
        return True
```

- [x] **Step 5: Implement `presentation/api.py`**

```python
"""HTTP API (presentation layer) over SupportService."""
from __future__ import annotations

from dataclasses import asdict

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from novamart.domain.services.support_service import SupportService
from novamart.domain.models import TurnResult
from novamart.presentation.ratelimit import SlidingWindowLimiter

RATE_LIMIT_DETAIL = "You're sending messages quickly. Please slow down and try again in a minute."


class MessageIn(BaseModel):
    message: str


def to_public(result: TurnResult) -> dict:
    data = asdict(result)
    data.pop("retrieved_chunks", None)
    return data


def create_app(service: SupportService, limiter: SlidingWindowLimiter | None = None) -> FastAPI:
    app = FastAPI(title="NovaMart Support API")
    limiter = limiter or SlidingWindowLimiter(10, 60)

    def check(cid: str) -> None:
        if not service.sessions.exists(cid):
            raise HTTPException(404, "Unknown conversation")
        if not limiter.allow(cid):
            raise HTTPException(429, RATE_LIMIT_DETAIL)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/conversations")
    def new_conversation() -> dict:
        return {"conversation_id": service.start_conversation()}

    @app.post("/conversations/{cid}/messages")
    def send(cid: str, body: MessageIn) -> dict:
        check(cid)
        return to_public(service.ask(cid, body.message))

    app.state.check = check
    app.state.service = service
    return app


def main_app() -> FastAPI:
    """Uvicorn factory: builds the real service."""
    from dotenv import load_dotenv

    from novamart.bootstrap import build_support_service
    from novamart.config import load_settings

    load_dotenv()
    return create_app(build_support_service(load_settings()))
```

- [x] **Step 6: Run tests and commit**

Run: `docker compose run --rm tests`
Expected: all passed

```bash
git add requirements.txt src/novamart/presentation tests/unit/test_ratelimit.py tests/unit/test_api.py
git commit -m "feat: FastAPI app with per-conversation rate limit

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 1.2: `api` compose service and live API test

- [x] **Step 1: Add to `compose.yaml`**

```yaml
  api:
    <<: *app
    command: uvicorn novamart.presentation.api:main_app --factory --host 0.0.0.0 --port 8080
    ports:
      - "8080:8080"
```

- [x] **Step 2: Write `tests/integration/test_api_live.py`**

```python
import pytest
from fastapi.testclient import TestClient

from novamart.presentation.api import create_app

pytestmark = pytest.mark.integration


def test_policy_question_over_api(service):
    client = TestClient(create_app(service))
    cid = client.post("/conversations").json()["conversation_id"]
    body = client.post(f"/conversations/{cid}/messages", json={"message": "How much is express shipping?"}).json()
    assert "14.99" in body["reply"]
```

- [x] **Step 3: Run**

Run: `docker compose run --rm integration pytest -m integration tests/integration/test_api_live.py -v` → 1 passed.
Run: `docker compose up -d api && curl -s localhost:8080/health && docker compose down` → `{"status":"ok"}`

- [x] **Step 4: Commit and push (end of Phase 1)**

```bash
git add compose.yaml tests/integration/test_api_live.py
git commit -m "feat: api compose service; live API test

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push
```

---

## Phase 2 — SQLite session store (data layer)

### Task 2.1: `SqliteSessionStore` swapped in via bootstrap

**Files:**
- Create: `src/novamart/data/sqlite_sessions.py`
- Modify: `src/novamart/config.py`, `src/novamart/bootstrap.py`, `compose.yaml`, `tests/fakes.py` (`make_settings` gets `session_db_path=None`)
- Test: `tests/unit/test_sqlite_sessions.py`, `tests/unit/test_config.py` (append)

**Interfaces:**
- Produces: `SqliteSessionStore(path: Path)` implementing `SessionStore`; `Settings.session_db_path: Path | None`.

- [x] **Step 1: Write the failing tests**

`tests/unit/test_sqlite_sessions.py`:

```python
from novamart.data.sqlite_sessions import SqliteSessionStore
from novamart.domain.models import SessionState


def test_state_survives_new_store(tmp_path):
    db = tmp_path / "sessions.db"
    store = SqliteSessionStore(db)
    s = store.get("conv_1")
    s.verified_email = "james.okafor@example.com"
    s.last_order_total = 179.0
    s.escalated_reasons.add("legal_threat")
    s.turns, s.off_topic_count = 3, 1
    store.save(s)
    assert SqliteSessionStore(db).get("conv_1") == SessionState(
        "conv_1", "james.okafor@example.com", 179.0, {"legal_threat"}, 3, 1)


def test_exists(tmp_path):
    store = SqliteSessionStore(tmp_path / "s.db")
    assert not store.exists("x")
    store.save(store.get("x"))
    assert store.exists("x")


def test_service_works_with_sqlite(tmp_path):
    from novamart.domain.services.support_service import SupportService
    from tests.fakes import FakeGateway, make_settings, reply_with
    store = SqliteSessionStore(tmp_path / "s.db")
    service = SupportService(FakeGateway([reply_with("ok")]), store, make_settings(tmp_path))
    cid = service.start_conversation()
    service.ask(cid, "hi")
    assert SqliteSessionStore(tmp_path / "s.db").get(cid).turns == 1
```

Append to `tests/unit/test_config.py`:

```python
def test_session_db_path():
    assert load_settings(ENV).session_db_path is None
    assert str(load_settings({**ENV, "NOVAMART_SESSION_DB": "/app/data/s.db"}).session_db_path) == "/app/data/s.db"
```

- [x] **Step 2: Run them to see them fail**

Run: `docker compose run --rm tests pytest tests/unit/test_sqlite_sessions.py tests/unit/test_config.py -v`
Expected: FAIL, `ModuleNotFoundError`

- [x] **Step 3: Implement `data/sqlite_sessions.py`**

```python
"""SessionStore adapter: SQLite (M2, D-24). Same port as InMemorySessionStore."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from pathlib import Path

from novamart.domain.models import SessionState


class SqliteSessionStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, state TEXT NOT NULL)")
        self._db.commit()

    def exists(self, conversation_id: str) -> bool:
        return self._db.execute("SELECT 1 FROM sessions WHERE id = ?", (conversation_id,)).fetchone() is not None

    def get(self, conversation_id: str) -> SessionState:
        row = self._db.execute("SELECT state FROM sessions WHERE id = ?", (conversation_id,)).fetchone()
        if row is None:
            return SessionState(conversation_id)
        data = json.loads(row[0])
        data["escalated_reasons"] = set(data["escalated_reasons"])
        return SessionState(**data)

    def save(self, session: SessionState) -> None:
        data = asdict(session)
        data["escalated_reasons"] = sorted(session.escalated_reasons)
        self._db.execute("INSERT OR REPLACE INTO sessions (id, state) VALUES (?, ?)",
                         (session.conversation_id, json.dumps(data)))
        self._db.commit()
```

- [x] **Step 4: Config and wiring**

`config.py`: add `session_db_path: Path | None = None` to `Settings`; in `load_settings`: `session_db_path=Path(env["NOVAMART_SESSION_DB"]) if env.get("NOVAMART_SESSION_DB") else None`.

`bootstrap.py` — the only place that picks data classes:

```python
from novamart.data.sqlite_sessions import SqliteSessionStore


def build_session_store(settings: Settings):
    return SqliteSessionStore(settings.session_db_path) if settings.session_db_path else InMemorySessionStore()
```

and use `sessions=build_session_store(settings)` in `build_support_service`.

`compose.yaml` `api` service: add

```yaml
    environment:
      - NOVAMART_SESSION_DB=/app/data/sessions.db
```

- [x] **Step 5: Run tests, commit, push (end of Phase 2)**

Run: `docker compose run --rm tests`
Expected: all passed

```bash
git add src/novamart tests compose.yaml
git commit -m "feat: SQLite session store in the data layer, selected in bootstrap

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push
```

---

## Phase 3 — Structured JSON logging

### Task 3.1: JSON formatter and per-turn event

**Files:**
- Create: `src/novamart/presentation/logging_setup.py`
- Modify: `src/novamart/domain/services/support_service.py`, `src/novamart/presentation/api.py`, `src/novamart/presentation/cli.py`
- Test: `tests/unit/test_logging.py`

**Interfaces:**
- Produces: `JsonFormatter`; `configure_logging(level="INFO")`; logger `novamart.turn` record `"turn"` with `extra={"event": {...}}` emitted by `SupportService.ask`.

- [x] **Step 1: Write the failing test**

```python
import json
import logging

from novamart.data.memory_sessions import InMemorySessionStore
from novamart.domain.services.support_service import SupportService
from novamart.presentation.logging_setup import JsonFormatter
from tests.fakes import FakeGateway, make_settings, reply_with


def test_formatter_outputs_json():
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "turn", None, None)
    record.event = {"conversation_id": "c1", "latency_ms": 5}
    data = json.loads(JsonFormatter().format(record))
    assert data["message"] == "turn" and data["conversation_id"] == "c1" and data["level"] == "INFO"


def test_turn_event_logged_without_message_text(tmp_path, caplog):
    service = SupportService(FakeGateway([reply_with("ok")]), InMemorySessionStore(), make_settings(tmp_path))
    cid = service.start_conversation()
    with caplog.at_level(logging.INFO, logger="novamart.turn"):
        service.ask(cid, "my secret question")
    event = caplog.records[-1].event
    assert event["conversation_id"] == cid
    assert {"latency_ms", "tools", "escalated", "input_tokens", "output_tokens", "blocked", "error",
            "off_topic_count"} <= set(event)
    assert "my secret question" not in json.dumps(event)
```

- [x] **Step 2: Run it to see it fail**

Run: `docker compose run --rm tests pytest tests/unit/test_logging.py -v`
Expected: FAIL, `ModuleNotFoundError`

- [x] **Step 3: Implement `presentation/logging_setup.py`**

```python
"""JSON log lines: one object per record; extra fields from record.event."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        data.update(getattr(record, "event", {}) or {})
        if record.exc_info:
            data["exception"] = self.formatException(record.exc_info)
        return json.dumps(data)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
```

- [x] **Step 4: Emit the event in `SupportService.ask`**

```python
import time

turn_log = logging.getLogger("novamart.turn")
```

```python
    def ask(self, conversation_id: str, message: str) -> TurnResult:
        started = time.monotonic()
        session = self.sessions.get(conversation_id)
        try:
            result = self._ask(conversation_id, message, session)
        finally:
            self.sessions.save(session)
        turn_log.info("turn", extra={"event": {
            "conversation_id": conversation_id,
            "latency_ms": round((time.monotonic() - started) * 1000),
            "tools": [c.name for c in result.tool_calls],
            "escalated": result.escalated,
            "escalation_source": result.escalation_source,
            "sources": result.sources,
            "input_tokens": result.usage["input_tokens"],
            "output_tokens": result.usage["output_tokens"],
            "blocked": result.blocked,
            "error": result.error,
            "off_topic_count": session.off_topic_count,
        }})
        return result
```

- [x] **Step 5:** Call `configure_logging("WARNING")` at the start of `cli.main()` and `configure_logging("INFO")` in `api.main_app()`.

- [x] **Step 6: Run tests, commit, push (end of Phase 3)**

Run: `docker compose run --rm tests`
Expected: all passed

```bash
git add src/novamart tests/unit/test_logging.py
git commit -m "feat: structured JSON logging with per-turn events (no message text)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push
```

---

## Phase 4 — Streaming

### Task 4.1: Streaming on the gateway port and Foundry adapter

**Files:**
- Modify: `src/novamart/domain/ports.py`, `src/novamart/data/foundry/gateway.py`, `tests/fakes.py`
- Test: `tests/unit/test_foundry_gateway.py` (append)

**Interfaces:**
- Produces (port): `AgentGateway.respond_stream(conversation_id, message) -> Iterator[tuple[str, object]]` and `submit_tool_outputs_stream(conversation_id, outputs) -> Iterator[tuple[str, object]]`, yielding `("delta", str)` zero or more times then exactly one `("final", AgentResponse)`.
- Produces (fakes): `FakeGateway` scripted items may be lists of events for stream calls; `stream_events(resp, chunks)` for the raw OpenAI fake.

- [x] **Step 1: Extend the port** (`domain/ports.py`)

```python
from collections.abc import Iterator


class AgentGateway(Protocol):
    def start_conversation(self) -> str: ...
    def respond(self, conversation_id: str, message: str) -> AgentResponse: ...
    def submit_tool_outputs(self, conversation_id: str, outputs: list[tuple[str, dict]]) -> AgentResponse: ...
    def respond_stream(self, conversation_id: str, message: str) -> Iterator[tuple[str, object]]: ...
    def submit_tool_outputs_stream(self, conversation_id: str,
                                   outputs: list[tuple[str, dict]]) -> Iterator[tuple[str, object]]: ...
```

- [x] **Step 2: Extend fakes** (append to `tests/fakes.py`; add the two methods to `FakeGateway`)

```python
def stream_events(resp, chunks):
    events = [SimpleNamespace(type="response.output_text.delta", delta=c) for c in chunks]
    events.append(SimpleNamespace(type="response.completed", response=resp))
    return events


def gateway_stream(text, chunks=None, **kw):
    """Scripted item for FakeGateway stream calls."""
    final = reply_with(text, **kw)
    return [("delta", c) for c in (chunks if chunks is not None else [text])] + [("final", final)]
```

In `FakeGateway`:

```python
    def respond_stream(self, conversation_id, message):
        self.calls.append(("respond_stream", conversation_id, message))
        yield from self._next()

    def submit_tool_outputs_stream(self, conversation_id, outputs):
        self.calls.append(("tools_stream", conversation_id, outputs))
        yield from self._next()
```

- [x] **Step 3: Write the failing adapter test** (append to `tests/unit/test_foundry_gateway.py`)

```python
from tests.fakes import stream_events


def test_respond_stream_yields_deltas_then_final(tmp_path):
    raw = response(message("Hi there", files=["shipping_faq.docx"]), text="Hi there")
    client = FakeOpenAI([stream_events(raw, ["Hi ", "there"])])
    events = list(FoundryAgentGateway(client, make_settings(tmp_path)).respond_stream("conv_1", "Hi"))
    assert events[:2] == [("delta", "Hi "), ("delta", "there")]
    assert events[-1][0] == "final" and events[-1][1].sources == ("shipping_faq.docx",)
    assert client.responses.calls[0]["stream"] is True
```

- [x] **Step 4: Run it to see it fail**

Run: `docker compose run --rm tests pytest tests/unit/test_foundry_gateway.py -v`
Expected: FAIL, `AttributeError: ... 'respond_stream'`

- [x] **Step 5: Implement in `data/foundry/gateway.py`**

```python
    def respond_stream(self, conversation_id: str, message: str):
        yield from self._stream(conversation_id, message)

    def submit_tool_outputs_stream(self, conversation_id: str, outputs: list[tuple[str, dict]]):
        items = [{"type": "function_call_output", "call_id": cid, "output": json.dumps(out)} for cid, out in outputs]
        yield from self._stream(conversation_id, items)

    def _stream(self, conversation_id: str, input_):
        final = None
        for event in self._create(conversation_id, input_, stream=True):
            if event.type == "response.output_text.delta":
                yield ("delta", event.delta)
            elif event.type == "response.completed":
                final = event.response
        if final is None:
            raise RuntimeError("stream ended without response.completed")
        yield ("final", to_agent_response(final))
```

Change `_create(self, conversation_id, input_)` to `_create(self, conversation_id, input_, stream=False)` and add `kwargs["stream"] = True` when `stream` is set.

- [x] **Step 6: Run tests and commit**

Run: `docker compose run --rm tests`
Expected: all passed

```bash
git add src/novamart/domain/ports.py src/novamart/data/foundry/gateway.py tests
git commit -m "feat: streaming on the gateway port and Foundry adapter

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 4.2: `SupportService.ask_stream()` and SSE endpoint

**Files:**
- Modify: `src/novamart/domain/services/support_service.py`, `src/novamart/presentation/api.py`
- Test: `tests/unit/test_stream.py`, `tests/unit/test_api.py` (append)

**Interfaces:**
- Produces: `SupportService.ask_stream(conversation_id, message) -> Iterator[dict]` yielding `{"type": "delta", "text": str}` … then exactly one `{"type": "done", "result": TurnResult}`; `POST /conversations/{cid}/messages/stream` (`text/event-stream`, `data: <json>\n\n`).

- [x] **Step 1: Write the failing tests** — `tests/unit/test_stream.py`:

```python
from novamart.data.json_orders import JsonOrderRepository
from novamart.data.memory_sessions import InMemorySessionStore
from novamart.domain.services.support_service import SAFE_ERROR_REPLY, SupportService
from novamart.domain.services.tools import ToolExecutor
from novamart.config import ROOT
from tests.fakes import FakeGateway, ListSink, call, gateway_stream, make_settings


def _service(tmp_path, scripted):
    sink = ListSink()
    tools = ToolExecutor(JsonOrderRepository.from_file(ROOT / "Test_Candidate_Pack" / "orders.json"), sink)
    return SupportService(FakeGateway(scripted), InMemorySessionStore(), make_settings(tmp_path),
                          tools=tools, escalations=sink)


def test_stream_deltas_then_done(tmp_path):
    service = _service(tmp_path, [gateway_stream("Hello there", ["Hello ", "there"], sources=["shipping_faq.docx"])])
    events = list(service.ask_stream(service.start_conversation(), "Hi"))
    assert [e["text"] for e in events if e["type"] == "delta"] == ["Hello ", "there"]
    assert events[-1]["type"] == "done"
    assert events[-1]["result"].reply == "Hello there" and events[-1]["result"].sources == ["shipping_faq.docx"]


def test_stream_with_tool_call(tmp_path):
    first = gateway_stream("", [], calls=[call("get_order_status",
                                               {"order_id": "ORD-10422", "email": "james.okafor@example.com"})])
    service = _service(tmp_path, [first, gateway_stream("It shipped.", ["It ", "shipped."])])
    events = list(service.ask_stream(service.start_conversation(), "status?"))
    assert events[-1]["result"].tool_calls[0].name == "get_order_status"
    assert "".join(e["text"] for e in events if e["type"] == "delta") == "It shipped."


def test_stream_error_yields_safe_reply(tmp_path):
    service = _service(tmp_path, [TimeoutError("x")])
    events = list(service.ask_stream(service.start_conversation(), "Hi"))
    assert len(events) == 1 and events[0]["type"] == "done"
    assert events[0]["result"].reply == SAFE_ERROR_REPLY


def test_stream_backup_escalation_appends_line(tmp_path):
    service = _service(tmp_path, [gateway_stream("I understand.")])
    events = list(service.ask_stream(service.start_conversation(), "I'm calling my lawyer"))
    assert "support specialist" in "".join(e["text"] for e in events if e["type"] == "delta")
    assert events[-1]["result"].escalation_source == "backup"


def test_stream_counts_strikes(tmp_path):
    refusal = "Sorry, I can only help with NovaMart orders, returns, warranty and shipping."
    service = _service(tmp_path, [gateway_stream(refusal)])
    cid = service.start_conversation()
    list(service.ask_stream(cid, "poem"))
    assert service.sessions.get(cid).off_topic_count == 1
```

- [x] **Step 2: Run it to see it fail**

Run: `docker compose run --rm tests pytest tests/unit/test_stream.py -v`
Expected: FAIL, `AttributeError: 'SupportService' object has no attribute 'ask_stream'`

- [x] **Step 3: Refactor `_ask` so both paths share post-processing**

In `support_service.py`, extract the code after the model calls into one method used by `ask` and `ask_stream`:

```python
    def _finish(self, message: str, session: SessionState, result: TurnResult,
                responses: list[AgentResponse]) -> None:
        result.reply = responses[-1].text
        result.sources = sorted({s for r in responses for s in r.sources})
        result.retrieved_chunks = [c for r in responses for c in r.chunks]
        self._apply_escalation(message, session, result)
        if not result.tool_calls and is_refusal(result.reply):
            session.off_topic_count += 1
            if self.refusals is not None:  # present if M1 Phase 8 was done
                self.refusals.record({"timestamp": datetime.now(timezone.utc).isoformat(),
                                      "conversation_id": session.conversation_id, "reason": "off_topic",
                                      "strike": session.off_topic_count, "message_chars": len(message)})
```

`_ask` then ends with `self._finish(message, session, result, responses); return result`. Also extract the tool-execution loop body into:

```python
    def _run_tools(self, calls, session: SessionState, result: TurnResult) -> list[tuple[str, dict]]:
        outputs = []
        for fc in calls:
            output = self.tools.execute(fc.name, fc.arguments, session)
            result.tool_calls.append(ToolCallRecord(fc.name, _safe_json(fc.arguments), output))
            outputs.append((fc.call_id, output))
        return outputs
```

and use it in `_converse`. Re-run the full unit suite: the non-streaming path must stay green.

- [x] **Step 4: Implement `ask_stream`**

```python
    def ask_stream(self, conversation_id: str, message: str):
        session = self.sessions.get(conversation_id)
        try:
            blocked = check_input(message, session, max_chars=self.settings.max_message_chars,
                                  max_turns=self.settings.max_turns,
                                  strike_limit=self.settings.off_topic_strike_limit)
            if blocked:
                yield {"type": "delta", "text": blocked.reply}
                yield {"type": "done", "result": TurnResult(reply=blocked.reply, blocked=blocked.code)}
                return
            session.turns += 1
            result = TurnResult(reply="")
            responses: list[AgentResponse] = []
            try:
                events = self.gateway.respond_stream(conversation_id, message)
                for _ in range(self.settings.max_tool_rounds + 1):
                    final = None
                    for kind, payload in events:
                        if kind == "delta":
                            yield {"type": "delta", "text": payload}
                        else:
                            final = payload
                    responses.append(final)
                    self._add_usage(result, final)
                    if not final.function_calls:
                        break
                    outputs = self._run_tools(final.function_calls, session, result)
                    events = self.gateway.submit_tool_outputs_stream(conversation_id, outputs)
                else:
                    raise ToolRoundLimit("too many tool rounds")
            except Exception as exc:
                log.exception("Streaming agent call failed for %s", conversation_id)
                yield {"type": "done", "result": TurnResult(reply=SAFE_ERROR_REPLY, error=type(exc).__name__)}
                return
            before = responses[-1].text
            self._finish(message, session, result, responses)
            if result.reply != before:
                yield {"type": "delta", "text": result.reply[len(before):]}
            yield {"type": "done", "result": result}
        finally:
            self.sessions.save(session)
```

- [x] **Step 5: SSE endpoint** (`presentation/api.py`, inside `create_app`)

```python
import json

from fastapi.responses import StreamingResponse
```

```python
    @app.post("/conversations/{cid}/messages/stream")
    def send_stream(cid: str, body: MessageIn) -> StreamingResponse:
        check(cid)

        def events():
            for event in service.ask_stream(cid, body.message):
                if event["type"] == "done":
                    event = {"type": "done", "result": to_public(event["result"])}
                yield f"data: {json.dumps(event)}\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")
```

Append to `tests/unit/test_api.py`:

```python
def test_stream_endpoint(tmp_path):
    from tests.fakes import gateway_stream
    client = _client(tmp_path, [gateway_stream("Hi!", ["Hi", "!"])])
    cid = client.post("/conversations").json()["conversation_id"]
    with client.stream("POST", f"/conversations/{cid}/messages/stream", json={"message": "Hi"}) as resp:
        lines = [l for l in resp.iter_lines() if l.startswith("data: ")]
    assert lines[0] == 'data: {"type": "delta", "text": "Hi"}'
    assert lines[-1].startswith('data: {"type": "done"')
```

- [x] **Step 6: Run tests, then a live check**

Run: `docker compose run --rm tests` → all passed.
Append to `tests/integration/test_api_live.py`:

```python
def test_stream_live(service):
    events = list(service.ask_stream(service.start_conversation(), "How much is express shipping?"))
    assert any(e["type"] == "delta" for e in events)
    assert "14.99" in events[-1]["result"].reply
```

Run: `docker compose run --rm integration pytest -m integration tests/integration/test_api_live.py -v` → 2 passed. If the SDK's stream event names differ, print `event.type` once and adjust the two names in `FoundryAgentGateway._stream`.

- [x] **Step 7: Commit and push (end of Phase 4)**

```bash
git add src/novamart tests
git commit -m "feat: streaming replies through SupportService and SSE endpoint

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push
```

---

## Phase 5 — Chainlit UI

### Task 5.1: Chainlit client with sources and escalation badge

**Files:**
- Create: `ui/__init__.py` (empty), `ui/sse.py`, `ui/chainlit_app.py`
- Test: `tests/unit/test_ui_sse.py`

**Interfaces:**
- Consumes: API endpoints from Phases 1 and 4; env `API_URL` (default `http://api:8080`).
- Produces: `parse_sse_lines(lines) -> Iterator[dict]`; `ESCALATION_BADGE`.

- [x] **Step 1: Write the failing test**

```python
from ui.sse import parse_sse_lines


def test_parse_sse_lines():
    lines = ['data: {"type": "delta", "text": "Hi"}', "", 'data: {"type": "done", "result": {"reply": "Hi"}}', ""]
    assert list(parse_sse_lines(lines)) == [
        {"type": "delta", "text": "Hi"},
        {"type": "done", "result": {"reply": "Hi"}},
    ]
```

- [x] **Step 2: Run it to see it fail**

Run: `docker compose run --rm tests pytest tests/unit/test_ui_sse.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'ui'`

- [x] **Step 3: Implement `ui/sse.py`**

```python
"""Minimal Server-Sent-Events line parser (no app imports)."""
from __future__ import annotations

import json
from collections.abc import Iterable, Iterator


def parse_sse_lines(lines: Iterable[str]) -> Iterator[dict]:
    for line in lines:
        if line.startswith("data: "):
            yield json.loads(line[len("data: "):])
```

- [x] **Step 4: Implement `ui/chainlit_app.py`**

```python
"""Chainlit chat UI. Talks to the NovaMart API over HTTP only (D-12)."""
from __future__ import annotations

import os

import chainlit as cl
import httpx

from ui.sse import parse_sse_lines

API_URL = os.environ.get("API_URL", "http://api:8080")
ESCALATION_BADGE = "Escalated to a NovaMart support specialist"
SOURCE_NAMES = {"returns_policy.pdf": "Returns Policy", "warranty_policy.pdf": "Warranty Policy",
                "shipping_faq.docx": "Shipping FAQ"}


@cl.on_chat_start
async def start() -> None:
    async with httpx.AsyncClient(base_url=API_URL, timeout=90) as client:
        resp = await client.post("/conversations")
        resp.raise_for_status()
    cl.user_session.set("conversation_id", resp.json()["conversation_id"])
    await cl.Message(content="Hi! I'm NovaMart's support assistant. Ask me about returns, warranty, "
                             "shipping or your order.").send()


@cl.on_message
async def on_message(msg: cl.Message) -> None:
    cid = cl.user_session.get("conversation_id")
    out = cl.Message(content="")
    result = None
    async with httpx.AsyncClient(base_url=API_URL, timeout=90) as client:
        async with client.stream("POST", f"/conversations/{cid}/messages/stream",
                                 json={"message": msg.content}) as resp:
            if resp.status_code != 200:
                detail = (await resp.aread()).decode()
                await cl.Message(content=detail).send()
                return
            async for line in resp.aiter_lines():
                for event in parse_sse_lines([line]):
                    if event["type"] == "delta":
                        await out.stream_token(event["text"])
                    elif event["type"] == "done":
                        result = event["result"]
    if result:
        if result.get("escalated"):
            out.content = f"**{ESCALATION_BADGE}**\n\n{out.content}"
        if result.get("sources"):
            names = [SOURCE_NAMES.get(s, s) for s in result["sources"]]
            out.elements = [cl.Text(name="Sources", content=", ".join(names), display="inline")]
    await out.send()
```

- [x] **Step 5: Run unit tests and commit**

Run: `docker compose run --rm tests`
Expected: all passed

```bash
git add ui tests/unit/test_ui_sse.py
git commit -m "feat: Chainlit UI with streaming, sources and escalation badge

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Phase 6 — Compose, docs, regression

### Task 6.1: `ui` service, README, full regression

- [x] **Step 1: Add the `ui` service to `compose.yaml`**

```yaml
  ui:
    <<: *app
    command: chainlit run ui/chainlit_app.py --host 0.0.0.0 --port 8000 --headless
    environment:
      - API_URL=http://api:8080
    ports:
      - "8000:8000"
    depends_on:
      - api
```

- [x] **Step 2: Manual check**

Run: `docker compose up -d api ui`, open `http://localhost:8000`. Check: streamed reply to "How much is express shipping?" with "Sources: Shipping FAQ"; lookup ORD-10422 + james.okafor@example.com; the angry/lawyer message shows the badge; `docker compose restart api`, then "and what about my other order?" still works (SQLite session). Screenshot → `docs/screenshots/chainlit.png`. Then `docker compose down`.

- [x] **Step 3: Full regression**

Run: `docker compose run --rm tests && docker compose run --rm integration && docker compose run --rm eval`
Expected: all tests pass; eval pass rate not lower than M1's. If lower, investigate before continuing.

- [x] **Step 4: Update README** — add "Run the web UI" (`docker compose up api ui`, open `localhost:8000`), API endpoints, rate limit, SQLite sessions (the adapter swap as the Clean Architecture example), JSON logging; remove those items from "What I'd do next" and the in-memory limitation.

- [x] **Step 5: Commit and push (M2 complete)**

```bash
git add compose.yaml README.md docs eval/results
git commit -m "feat: ui compose service, README for M2, regression results

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push
```

## Spec coverage

| Spec | Task |
|---|---|
| FR-8.2 FastAPI backend | 1.1, 1.2 |
| FR-8.3 Chainlit via HTTP, sources | 5.1, 6.1 |
| FR-8.4 / D-24 SQLite sessions via adapter | 2.1 |
| FR-10.3 per-conversation rate limit | 1.1 |
| D-10 streaming in M2 | 4.1, 4.2 |
| D-20 structured logging, escalation badge | 3.1, 5.1 |
| D-23 clean architecture | data layer in 2.1, 4.1; domain ports in 4.1; presentation in 1.1, 3.1 |
| C-11 containers | 1.2, 6.1 |
| NFR-7 no message text in logs | 3.1 |
