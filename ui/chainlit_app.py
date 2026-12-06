"""Chainlit chat UI. Talks to the NovaMart API over HTTP only (D-12); never imports novamart."""
from __future__ import annotations

import json
import os

import chainlit as cl
import httpx

from ui.sse import parse_sse_lines

API_URL = os.environ.get("API_URL", "http://api:8080")
ESCALATION_BADGE = "Escalated to a NovaMart support specialist"
SOURCE_NAMES = {"returns_policy.pdf": "Returns Policy", "warranty_policy.pdf": "Warranty Policy",
                "shipping_faq.docx": "Shipping FAQ"}
UNAVAILABLE = "NovaMart support is not reachable right now. Please try again in a moment."


@cl.on_chat_start
async def start() -> None:
    try:
        async with httpx.AsyncClient(base_url=API_URL, timeout=90) as client:
            resp = await client.post("/conversations")
            resp.raise_for_status()
    except httpx.HTTPError:
        await cl.Message(content=UNAVAILABLE).send()
        return
    cl.user_session.set("conversation_id", resp.json()["conversation_id"])
    await cl.Message(content="Hi! I'm NovaMart's support assistant. Ask me about returns, warranty, "
                             "shipping or your order.").send()


@cl.on_message
async def on_message(msg: cl.Message) -> None:
    cid = cl.user_session.get("conversation_id")
    if not cid:
        await cl.Message(content=UNAVAILABLE).send()
        return
    out = cl.Message(content="")
    result = None
    try:
        async with httpx.AsyncClient(base_url=API_URL, timeout=120) as client:
            async with client.stream("POST", f"/conversations/{cid}/messages/stream",
                                     json={"message": msg.content}) as resp:
                if resp.status_code != 200:
                    body = (await resp.aread()).decode()
                    try:
                        body = json.loads(body).get("detail", body)
                    except ValueError:
                        pass
                    await cl.Message(content=body).send()
                    return
                async for line in resp.aiter_lines():
                    for event in parse_sse_lines([line]):
                        if event["type"] == "delta":
                            await out.stream_token(event["text"])
                        elif event["type"] == "done":
                            result = event["result"]
    except httpx.HTTPError:
        await cl.Message(content=UNAVAILABLE).send()
        return
    await out.send()  # finalise the streamed message
    if not result:
        return
    if result.get("escalated"):
        out.content = f"**{ESCALATION_BADGE}**\n\n{out.content}"
        await out.update()
    if result.get("sources"):
        names = [SOURCE_NAMES.get(s, s) for s in result["sources"]]
        # A streamed message is already on screen, so attach the sources to it explicitly.
        await cl.Text(name="Sources", content=", ".join(names), display="inline").send(for_id=out.id)
