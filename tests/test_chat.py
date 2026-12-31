import pytest
from fastapi.testclient import TestClient

import app as app_module
from llm import LLMError

client = TestClient(app_module.app)


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "chat_test.db"))


def test_index_serves_html():
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "MAYA" in response.text


def test_chat_returns_model_reply_and_persists_history(monkeypatch):
    captured = {}

    def fake_ask(messages):
        captured["messages"] = messages
        return "Here is a concise explanation of normalization."

    monkeypatch.setattr(app_module, "ask", fake_ask)

    response = client.post("/chat", json={"message": "Explain normalization"})
    assert response.status_code == 200
    assert response.json()["reply"] == "Here is a concise explanation of normalization."
    assert captured["messages"][-1] == {"role": "user", "content": "Explain normalization"}

    state = client.get("/state").json()
    assert [m["text"] for m in state["messages"]] == [
        "Explain normalization",
        "Here is a concise explanation of normalization.",
    ]


def test_chat_handles_llm_error(monkeypatch):
    def fake_ask(messages):
        raise LLMError("LLM rate limit reached. Please wait a moment and try again.")

    monkeypatch.setattr(app_module, "ask", fake_ask)

    response = client.post("/chat", json={"message": "Hello"})
    assert response.status_code == 502
    assert "rate limit" in response.json()["detail"].lower()

    state = client.get("/state").json()
    assert state["messages"] == []


def test_chat_rejects_empty_message():
    response = client.post("/chat", json={"message": "   "})
    assert response.status_code == 400
    assert response.json()["detail"] == "Message cannot be empty."
