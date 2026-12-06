"""One customer turn. Depends only on ports, the domain and settings."""
from __future__ import annotations

import contextvars
import json
import logging
import queue
import threading
import time
from datetime import datetime, timezone

from novamart.config import Settings
from novamart.domain.limits import check_input
from novamart.domain.models import (AgentResponse, ContentFiltered, MissingToolOutput, SessionState,
                                    ToolCallRecord, TurnResult)
from novamart.domain.ports import AgentGateway, EventSink, SessionStore
from novamart.domain.rules import backup_escalation_reason, is_off_topic_refusal
from novamart.domain.services.tools import escalate_to_human

log = logging.getLogger(__name__)
turn_log = logging.getLogger("novamart.turn")

class ToolRoundLimit(RuntimeError):
    pass


def _safe_json(text: str) -> dict:
    try:
        return json.loads(text or "{}")
    except json.JSONDecodeError:
        return {"_raw": text}


HANDOVER_LINE = "I've also passed this conversation to a NovaMart support specialist, who will follow up with you."

CONTENT_FILTER_REPLY = ("I can't process that message as written. Please describe your order, return, "
                        "warranty or delivery question in your own words.")

BUSY_REPLY = "Still answering your previous message. Please wait a moment and send it again."

# Marker passed through on_delta when a new model round starts (after a tool call), so streaming
# can tell earlier-round text (e.g. "Let me check…") from the final answer.
ROUND_BREAK = object()

SAFE_ERROR_REPLY = ("Sorry, I'm having trouble right now. Please try again in a moment, "
                    "or contact the NovaMart Help Centre.")

# Stand-in output for a function call whose real output was lost.
LOST_TOOL_OUTPUT = {"error": "tool_result_lost",
                    "message": "The result of this tool call was lost. Call the tool again if you still need it."}
MAX_ORPHAN_REPAIRS = 3


class SupportService:
    def __init__(self, gateway: AgentGateway, sessions: SessionStore, settings: Settings,
                 tools=None, escalations: EventSink | None = None, refusals: EventSink | None = None) -> None:
        self.gateway = gateway
        self.sessions = sessions
        self.settings = settings
        self.tools = tools
        self.escalations = escalations
        self.refusals = refusals
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    def _lock_for(self, conversation_id: str) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(conversation_id, threading.Lock())

    def is_busy(self, conversation_id: str) -> bool:
        """True while a turn for this conversation is still running (even if its client went away)."""
        return self._lock_for(conversation_id).locked()

    def start_conversation(self) -> str:
        conversation_id = self.gateway.start_conversation()
        self.sessions.save(self.sessions.get(conversation_id))
        return conversation_id

    def ask(self, conversation_id: str, message: str, on_delta=None) -> TurnResult:
        lock = self._lock_for(conversation_id)
        if not lock.acquire(blocking=False):  # one turn at a time per conversation
            return TurnResult(reply=BUSY_REPLY, blocked="busy")
        try:
            return self._ask_locked(conversation_id, message, on_delta)
        finally:
            lock.release()

    def _ask_locked(self, conversation_id: str, message: str, on_delta) -> TurnResult:
        started = time.monotonic()
        session = self.sessions.get(conversation_id)
        try:
            result = self._ask(conversation_id, message, session, on_delta)
        finally:
            self.sessions.save(session)
        turn_log.info("turn", extra={"event": {  # IDs, counts and timings only, never message text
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

    def ask_stream(self, conversation_id: str, message: str):
        """Yield {"type": "delta", "text": ...} pieces, then one {"type": "done", "result": TurnResult}.

        Runs the normal ask() in a worker thread (copying the context so tracing spans stay nested),
        so streaming keeps every safeguard of a normal turn.
        """
        events: queue.Queue = queue.Queue()
        streamed: list[str] = []
        box: dict = {}
        ctx = contextvars.copy_context()

        def work() -> None:
            try:
                box["result"] = ctx.run(self.ask, conversation_id, message, events.put)
            except Exception as exc:  # ask() handles its own errors; this is a last resort
                log.exception("Streaming turn failed for conversation %s", conversation_id)
                box["result"] = TurnResult(reply=SAFE_ERROR_REPLY, error=type(exc).__name__)
            finally:
                events.put(None)

        threading.Thread(target=work, daemon=True).start()
        final_round: list[str] = []
        while (piece := events.get()) is not None:
            if piece is ROUND_BREAK:
                final_round = []
                continue
            streamed.append(piece)
            final_round.append(piece)
            yield {"type": "delta", "text": piece}
        result = box["result"]
        last = "".join(final_round)
        # result.reply is the final round's text, maybe plus the backup handover line. Send only what
        # the customer has not seen yet; never repeat earlier rounds (text written before a tool call).
        if last and result.reply.startswith(last):
            extra = result.reply[len(last):]
        elif not streamed:
            extra = result.reply  # blocked, busy, content filter, error: nothing was streamed
        else:
            extra = "\n\n" + result.reply  # stream broke off; show the safe reply after it
        if extra:
            yield {"type": "delta", "text": extra}
        yield {"type": "done", "result": result}

    def _ask(self, conversation_id: str, message: str, session: SessionState, on_delta=None) -> TurnResult:
        blocked = check_input(message, session, max_chars=self.settings.max_message_chars,
                              max_turns=self.settings.max_turns,
                              strike_limit=self.settings.off_topic_strike_limit)
        if blocked:
            return TurnResult(reply=blocked.reply, blocked=blocked.code)
        session.turns += 1
        result = TurnResult(reply="")
        try:
            responses = self._converse(conversation_id, message, session, result, on_delta)
        except ContentFiltered:
            log.warning("Message blocked by content filter in conversation %s", conversation_id)
            return TurnResult(reply=CONTENT_FILTER_REPLY, blocked="content_filter")
        except Exception as exc:  # network, auth, timeout, API errors
            log.exception("Agent call failed for conversation %s", conversation_id)
            return TurnResult(reply=SAFE_ERROR_REPLY, error=type(exc).__name__)
        result.reply = responses[-1].text
        if not result.reply.strip():
            log.warning("Empty model reply in conversation %s", conversation_id)
            return TurnResult(reply=SAFE_ERROR_REPLY, error="EmptyReply", tool_calls=result.tool_calls,
                              usage=result.usage)
        result.sources = sorted({s for r in responses for s in r.sources})
        result.retrieved_chunks = [c for r in responses for c in r.chunks]
        self._apply_escalation(message, session, result)
        if not result.tool_calls and is_off_topic_refusal(result.reply):
            session.off_topic_count += 1
            if self.refusals is not None:
                self.refusals.record({
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "conversation_id": session.conversation_id,
                    "reason": "off_topic",
                    "strike": session.off_topic_count,
                    "message_chars": len(message),
                })
        return result

    def _apply_escalation(self, message: str, session: SessionState, result: TurnResult) -> None:
        if any(c.name == "escalate_to_human" and c.output.get("escalated") for c in result.tool_calls):
            result.escalated, result.escalation_source = True, "agent"
            return
        if self.escalations is None:
            return
        reason = backup_escalation_reason(message, session.last_order_total)
        if reason and reason not in session.escalated_reasons:
            escalate_to_human(reason, f"[backup rule] {message[:300]}", session=session,
                              sink=self.escalations, source="backup")
            result.escalated, result.escalation_source = True, "backup"
            result.reply = f"{result.reply}\n\n{HANDOVER_LINE}".strip()

    def _first_response(self, conversation_id: str, message: str, session: SessionState,
                        on_delta=None) -> AgentResponse:
        """Send the message, first delivering any tool outputs that never reached the model.

        If the platform still reports a function call without output (a gap left before this
        session tracked pending outputs), answer it with LOST_TOOL_OUTPUT and resend.
        """
        pending = list(session.pending_tool_outputs)
        for _ in range(MAX_ORPHAN_REPAIRS + 1):
            try:
                extra = {"on_delta": on_delta} if on_delta is not None else {}
                resp = self.gateway.respond(conversation_id, message, pending, **extra) if pending \
                    else self.gateway.respond(conversation_id, message, **extra)
            except MissingToolOutput as exc:
                if any(cid == exc.call_id for cid, _ in pending):
                    raise
                log.warning("Repairing function call %s without output in conversation %s",
                            exc.call_id, conversation_id)
                pending.append((exc.call_id, LOST_TOOL_OUTPUT))
                continue
            session.pending_tool_outputs = []
            return resp
        raise MissingToolOutput(pending[-1][0])

    def _converse(self, conversation_id: str, message: str, session: SessionState,
                  result: TurnResult, on_delta=None) -> list[AgentResponse]:
        extra = {"on_delta": on_delta} if on_delta is not None else {}
        responses = [self._first_response(conversation_id, message, session, on_delta)]
        self._add_usage(result, responses[-1])
        for _ in range(self.settings.max_tool_rounds):
            calls = responses[-1].function_calls
            if not calls:
                return responses
            outputs = []
            for fc in calls:
                output = self.tools.execute(fc.name, fc.arguments, session)
                result.tool_calls.append(ToolCallRecord(fc.name, _safe_json(fc.arguments), output))
                outputs.append((fc.call_id, output))
            if on_delta is not None:
                on_delta(ROUND_BREAK)
            try:
                responses.append(self.gateway.submit_tool_outputs(conversation_id, outputs, **extra))
            except Exception:
                # The call is stored in the conversation but its output is not; keep the output
                # so the next turn can deliver it, otherwise every later turn fails.
                session.pending_tool_outputs = outputs
                raise
            self._add_usage(result, responses[-1])
        pending = responses[-1].function_calls
        if pending:
            # Answer every open call so the Foundry conversation stays usable for the next turn.
            limit_output = {"error": "Tool limit reached for this turn. Apologise and offer a support specialist."}
            try:
                self.gateway.submit_tool_outputs(conversation_id, [(fc.call_id, limit_output) for fc in pending])
            except Exception:
                log.exception("Could not close pending tool calls in conversation %s", conversation_id)
            raise ToolRoundLimit("too many tool rounds")
        return responses

    @staticmethod
    def _add_usage(result: TurnResult, resp: AgentResponse) -> None:
        result.usage["input_tokens"] += resp.input_tokens
        result.usage["output_tokens"] += resp.output_tokens
