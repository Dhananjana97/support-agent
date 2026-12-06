import pytest
from fastapi.testclient import TestClient

from novamart.presentation.api import create_app

pytestmark = pytest.mark.integration


def test_policy_question_over_api(service):
    client = TestClient(create_app(service))
    cid = client.post("/conversations").json()["conversation_id"]
    body = client.post(f"/conversations/{cid}/messages", json={"message": "How much is express shipping?"}).json()
    assert "14.99" in body["reply"]
