"""One customer turn. Depends only on ports, the domain and settings."""
from __future__ import annotations

import json
import logging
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

    def start_conversation(self) -> str:
        conversation_id = self.gateway.start_conversation()
        self.sessions.save(self.sessions.get(conversation_id))
        return conversation_id

    def ask(self, conversation_id: str, message: str) -> TurnResult:
        started = time.monotonic()
        session = self.sessions.get(conversation_id)
        try:
            result = self._ask(conversation_id, message, session)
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

    def _ask(self, conversation_id: str, message: str, session: SessionState) -> TurnResult:
        blocked = check_input(message, session, max_chars=self.settings.max_message_chars,
                              max_turns=self.settings.max_turns,
                              strike_limit=self.settings.off_topic_strike_limit)
        if blocked:
            return TurnResult(reply=blocked.reply, blocked=blocked.code)
        session.turns += 1
        result = TurnResult(reply="")
        try:
            responses = self._converse(conversation_id, message, session, result)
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

    def _first_response(self, conversation_id: str, message: str, session: SessionState) -> AgentResponse:
        """Send the message, first delivering any tool outputs that never reached the model.

        If the platform still reports a function call without output (a gap left before this
        session tracked pending outputs), answer it with LOST_TOOL_OUTPUT and resend.
        """
        pending = list(session.pending_tool_outputs)
        for _ in range(MAX_ORPHAN_REPAIRS + 1):
            try:
                resp = self.gateway.respond(conversation_id, message, pending) if pending \
                    else self.gateway.respond(conversation_id, message)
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
                  result: TurnResult) -> list[AgentResponse]:
        responses = [self._first_response(conversation_id, message, session)]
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
            try:
                responses.append(self.gateway.submit_tool_outputs(conversation_id, outputs))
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
