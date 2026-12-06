"""One customer turn. Depends only on ports, the domain and settings."""
from __future__ import annotations

import json
import logging

from novamart.config import Settings
from novamart.domain.limits import check_input
from novamart.domain.models import AgentResponse, ContentFiltered, SessionState, ToolCallRecord, TurnResult
from novamart.domain.ports import AgentGateway, EventSink, SessionStore
from novamart.domain.rules import backup_escalation_reason, is_off_topic_refusal
from novamart.domain.services.tools import escalate_to_human

log = logging.getLogger(__name__)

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
        session = self.sessions.get(conversation_id)
        try:
            return self._ask(conversation_id, message, session)
        finally:
            self.sessions.save(session)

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
        result.sources = sorted({s for r in responses for s in r.sources})
        result.retrieved_chunks = [c for r in responses for c in r.chunks]
        self._apply_escalation(message, session, result)
        if not result.tool_calls and is_off_topic_refusal(result.reply):
            session.off_topic_count += 1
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

    def _converse(self, conversation_id: str, message: str, session: SessionState,
                  result: TurnResult) -> list[AgentResponse]:
        responses = [self.gateway.respond(conversation_id, message)]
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
            responses.append(self.gateway.submit_tool_outputs(conversation_id, outputs))
            self._add_usage(result, responses[-1])
        if responses[-1].function_calls:
            raise ToolRoundLimit("too many tool rounds")
        return responses

    @staticmethod
    def _add_usage(result: TurnResult, resp: AgentResponse) -> None:
        result.usage["input_tokens"] += resp.input_tokens
        result.usage["output_tokens"] += resp.output_tokens
