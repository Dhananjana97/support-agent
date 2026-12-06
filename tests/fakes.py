"""Offline stand-ins: fake ports for domain tests, fake OpenAI client for data-layer tests."""
import json
from pathlib import Path
from types import SimpleNamespace

from novamart.config import ROOT, Settings
from novamart.domain.models import AgentResponse, FunctionCall


# ---- fakes for ports (domain service tests) ----

class FakeGateway:
    def __init__(self, scripted=()):
        self.scripted = list(scripted)
        self.calls = []
        self._count = 0

    def start_conversation(self) -> str:
        self._count += 1
        return f"conv_{self._count}"

    def respond(self, conversation_id, message, pending_outputs=(), on_delta=None):
        if pending_outputs:
            self.calls.append(("respond", conversation_id, message, list(pending_outputs)))
        else:
            self.calls.append(("respond", conversation_id, message))
        return self._next(on_delta)

    def submit_tool_outputs(self, conversation_id, outputs, on_delta=None):
        self.calls.append(("tools", conversation_id, outputs))
        return self._next(on_delta)

    def _next(self, on_delta=None):
        item = self.scripted.pop(0)
        if isinstance(item, Exception):
            raise item
        if on_delta is not None and item.text:
            # Stream the reply in word-sized pieces, like the real gateway would.
            words = item.text.split(" ")
            for i, word in enumerate(words):
                on_delta(word + (" " if i < len(words) - 1 else ""))
        return item


class ListSink:
    def __init__(self):
        self.entries = []

    def record(self, entry: dict) -> None:
        self.entries.append(entry)


def reply_with(text="", sources=(), chunks=(), calls=(), tokens=(10, 5)) -> AgentResponse:
    return AgentResponse(text=text, function_calls=tuple(calls), sources=tuple(sources), chunks=tuple(chunks),
                         input_tokens=tokens[0], output_tokens=tokens[1])


def call(name, args, call_id="call_1") -> FunctionCall:
    return FunctionCall(call_id=call_id, name=name, arguments=json.dumps(args))


# ---- fake OpenAI client (Foundry data-layer tests) ----

class FakeResponses:
    def __init__(self, scripted):
        self.scripted = list(scripted)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        item = self.scripted.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeOpenAI:
    def __init__(self, scripted=()):
        self.responses = FakeResponses(scripted)
        self.conversations = SimpleNamespace(create=lambda: SimpleNamespace(id="conv_x"))


def fn_call(name, args, call_id="call_1"):
    return SimpleNamespace(type="function_call", name=name, arguments=json.dumps(args), call_id=call_id)


def message(text, files=()):
    annotations = [SimpleNamespace(type="file_citation", filename=f, file_id=f"file_{f}") for f in files]
    return SimpleNamespace(type="message", content=[SimpleNamespace(type="output_text", text=text, annotations=annotations)])


def search_call(results=()):
    return SimpleNamespace(type="file_search_call", results=[
        SimpleNamespace(filename=f, text=t, score=s) for f, t, s in results])


def response(*items, text="", input_tokens=10, output_tokens=5):
    return SimpleNamespace(output=list(items), output_text=text,
                           usage=SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens))


def make_settings(tmp_path: Path, **overrides) -> Settings:
    values = dict(
        project_endpoint="https://example/api/projects/p",
        model_name="gpt-5-mini",
        agent_name="novamart-support-agent",
        vector_store_name="novamart-policies",
        orders_path=ROOT / "Test_Candidate_Pack" / "orders.json",
        policy_files=(),
        prompt_path=ROOT / "prompts" / "system.md",
        escalation_log_path=tmp_path / "escalations.log",
        refusal_log_path=tmp_path / "logs" / "refusals.jsonl",
        include_search_results=True,
    )
    values.update(overrides)
    return Settings(**values)


def stream_events(resp, chunks):
    """Raw OpenAI streaming events: text deltas, then response.completed."""
    events = [SimpleNamespace(type="response.output_text.delta", delta=c) for c in chunks]
    events.append(SimpleNamespace(type="response.completed", response=resp))
    return events
