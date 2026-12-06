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
