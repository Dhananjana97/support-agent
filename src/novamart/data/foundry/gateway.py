"""AgentGateway implementation for Microsoft Foundry (v2 Responses API, D-9)."""
from __future__ import annotations

import json
import re

from novamart.config import Settings
from novamart.domain.models import AgentResponse, ContentFiltered, FunctionCall, MissingToolOutput


def _is_content_filter_block(exc: Exception) -> bool:
    """Foundry returns HTTP 400 when the content filter / Prompt Shields blocks a prompt."""
    if getattr(exc, "status_code", None) != 400:
        return False
    return getattr(exc, "code", None) == "content_filter" or "content management policy" in str(exc)


_MISSING_OUTPUT = re.compile(r"No tool output found for function call (\S+?)\.?(?:\s|$)")


def _missing_output_call_id(exc: Exception) -> str | None:
    """HTTP 400 when the conversation has a function call that never got its output."""
    if getattr(exc, "status_code", None) != 400:
        return None
    match = _MISSING_OUTPUT.search(str(exc))
    return match.group(1) if match else None


def _map_platform_error(exc: Exception) -> Exception | None:
    """Turn Foundry's HTTP 400s into domain exceptions; None if it is some other error."""
    if _is_content_filter_block(exc):
        return ContentFiltered(str(exc))
    orphan = _missing_output_call_id(exc)
    if orphan:
        return MissingToolOutput(orphan)
    return None


def _error_from_event(event) -> Exception:
    """An `error` event inside a stream (same causes as an HTTP 400 on create())."""
    message = str(getattr(event, "message", "") or "")
    if getattr(event, "code", None) == "content_filter" or "content management policy" in message:
        return ContentFiltered(message)
    match = _MISSING_OUTPUT.search(message)
    if match:
        return MissingToolOutput(match.group(1))
    return RuntimeError(f"stream error: {message}")


def _output_items(outputs: list[tuple[str, dict]]) -> list[dict]:
    return [{"type": "function_call_output", "call_id": cid, "output": json.dumps(out)} for cid, out in outputs]


def to_agent_response(resp) -> AgentResponse:
    calls, sources, chunks = [], [], []
    for item in getattr(resp, "output", None) or []:
        if item.type == "function_call":
            calls.append(FunctionCall(call_id=item.call_id, name=item.name, arguments=item.arguments or "{}"))
        elif item.type == "message":
            for part in getattr(item, "content", None) or []:
                for ann in getattr(part, "annotations", None) or []:
                    if getattr(ann, "type", "") == "file_citation":
                        name = getattr(ann, "filename", None) or getattr(ann, "file_id", "unknown")
                        if name not in sources:
                            sources.append(name)
        elif item.type == "file_search_call":
            for r in getattr(item, "results", None) or []:
                chunks.append({"filename": getattr(r, "filename", None), "text": getattr(r, "text", ""),
                               "score": getattr(r, "score", None)})
    usage = getattr(resp, "usage", None)
    return AgentResponse(
        text=getattr(resp, "output_text", "") or "",
        function_calls=tuple(calls),
        sources=tuple(sorted(sources)),
        chunks=tuple(chunks),
        input_tokens=getattr(usage, "input_tokens", 0) or 0,
        output_tokens=getattr(usage, "output_tokens", 0) or 0,
    )


class FoundryAgentGateway:
    def __init__(self, openai_client, settings: Settings) -> None:
        self.client = openai_client
        self.settings = settings

    def start_conversation(self) -> str:
        return self.client.conversations.create().id

    def respond(self, conversation_id: str, message: str, pending_outputs: list[tuple[str, dict]] = (),
                on_delta=None) -> AgentResponse:
        input_ = message
        if pending_outputs:
            input_ = _output_items(pending_outputs) + [{"role": "user", "content": message}]
        return self._run(conversation_id, input_, on_delta)

    def submit_tool_outputs(self, conversation_id: str, outputs: list[tuple[str, dict]],
                            on_delta=None) -> AgentResponse:
        return self._run(conversation_id, _output_items(outputs), on_delta)

    def _run(self, conversation_id: str, input_, on_delta) -> AgentResponse:
        if on_delta is None:
            return to_agent_response(self._create(conversation_id, input_))
        final = None
        try:
            for event in self._create(conversation_id, input_, stream=True):
                if event.type == "response.output_text.delta":
                    on_delta(event.delta)
                elif event.type in ("response.completed", "response.incomplete", "response.failed"):
                    final = event.response  # incomplete (e.g. token cap) still carries the text so far
                elif event.type == "error":
                    raise _error_from_event(event)
        except (ContentFiltered, MissingToolOutput):
            raise
        except Exception as exc:  # errors raised while reading the stream, not only from create()
            mapped = _map_platform_error(exc)
            if mapped is not None:
                raise mapped from exc
            raise
        if final is None:
            raise RuntimeError("stream ended without a final response event")
        return to_agent_response(final)

    def _create(self, conversation_id: str, input_, stream: bool = False):
        kwargs = dict(
            conversation=conversation_id,
            input=input_,
            max_output_tokens=self.settings.max_output_tokens,
            extra_body={"agent_reference": {"name": self.settings.agent_name, "type": "agent_reference"}},
        )
        if self.settings.include_search_results:
            kwargs["include"] = ["file_search_call.results"]
        if stream:
            kwargs["stream"] = True
        try:
            return self.client.responses.create(**kwargs)
        except Exception as exc:
            mapped = _map_platform_error(exc)
            if mapped is not None:
                raise mapped from exc
            raise
