"""HTTP API (presentation layer) over SupportService."""
from __future__ import annotations

import json
from dataclasses import asdict

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from novamart.domain.models import TurnResult
from novamart.presentation.ratelimit import SlidingWindowLimiter

BUSY_DETAIL = "Still answering your previous message. Please wait a moment and send it again."
RATE_LIMIT_DETAIL = "You're sending messages quickly. Please slow down and try again in a minute."


class MessageIn(BaseModel):
    message: str


def to_public(result: TurnResult) -> dict:
    data = asdict(result)
    data.pop("retrieved_chunks", None)
    return data


def create_app(service, limiter: SlidingWindowLimiter | None = None) -> FastAPI:
    """`service` is a SupportService (or its tracing wrapper): start_conversation(), ask(), sessions."""
    app = FastAPI(title="NovaMart Support API")
    limiter = limiter or SlidingWindowLimiter(10, 60)

    def check(cid: str) -> None:
        if not service.sessions.exists(cid):
            raise HTTPException(404, "Unknown conversation")
        if service.is_busy(cid):  # a turn is still running, even if its client disconnected (Stop)
            raise HTTPException(409, BUSY_DETAIL)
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

    @app.post("/conversations/{cid}/messages/stream")
    def send_stream(cid: str, body: MessageIn) -> StreamingResponse:
        check(cid)

        def events():
            for event in service.ask_stream(cid, body.message):
                if event["type"] == "done":
                    event = {"type": "done", "result": to_public(event["result"])}
                yield f"data: {json.dumps(event)}\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")

    app.state.check = check
    app.state.service = service
    return app


def main_app() -> FastAPI:
    """Uvicorn factory: builds the real service."""
    from dotenv import load_dotenv

    from novamart.bootstrap import build_support_service
    from novamart.config import load_settings

    from novamart.presentation.logging_setup import configure_logging

    load_dotenv()
    configure_logging("INFO")  # JSON to stderr; docker compose logs api
    return create_app(build_support_service(load_settings()))
