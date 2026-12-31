import json

import pytest
from fastapi.testclient import TestClient

import app as app_module
import db
import llm
import memory

client = TestClient(app_module.app)


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "memory_test.db"))
    db.init_db()


def test_parse_model_json_valid_and_fenced():
    raw = '```json\n{"reply": "Got it!", "memories": ["Exam is on Friday"], "tasks": []}\n```'
    parsed = llm.parse_model_json(raw)
    assert parsed == {
        "reply": "Got it!",
        "memories": ["Exam is on Friday"],
        "tasks": [],
    }


def test_parse_model_json_invalid_returns_none():
    assert llm.parse_model_json("Not JSON at all") is None
    assert llm.parse_model_json('{"reply": "hi", "memories": "not-a-list"}') is None


def test_save_memories_blocks_secrets_and_duplicates():
    saved = memory.save_memories([
        "Weak in DBMS",
        "Weak in DBMS",
        "My password is hunter2",
        "API key is AIzaSyDummyKey1234567890",
    ])
    assert saved == ["Weak in DBMS"]
    assert [m["text"] for m in db.get_all_memories()] == ["Weak in DBMS"]


def test_memory_recalled_and_deleted(monkeypatch):
    captured_prompts = []

    def fake_ask(messages):
        captured_prompts.append(messages[0]["content"])
        return json.dumps({
            "reply": "Noted that you are weak in DBMS.",
            "memories": ["Weak in DBMS"],
            "tasks": [],
        })

    monkeypatch.setattr(app_module, "ask", fake_ask)

    res1 = client.post("/chat", json={"message": "I am weak in DBMS"})
    assert res1.status_code == 200
    memories = res1.json()["memories"]
    assert len(memories) == 1
    assert memories[0]["text"] == "Weak in DBMS"

    # Second call should include the saved memory in the system prompt
    client.post("/chat", json={"message": "What should I focus on?"})
    assert "Weak in DBMS" in captured_prompts[-1]

    # Delete memory
    mem_id = memories[0]["id"]
    del_res = client.delete(f"/memories/{mem_id}")
    assert del_res.status_code == 200
    assert db.get_all_memories() == []


def test_invalid_json_saves_no_memories(monkeypatch):
    monkeypatch.setattr(app_module, "ask", lambda _msgs: "Plain text reply without JSON")

    res = client.post("/chat", json={"message": "Hi"})
    assert res.status_code == 200
    assert res.json()["reply"] == "Plain text reply without JSON"
    assert db.get_all_memories() == []


def test_clear_history():
    db.add_message("user", "Hello")
    db.add_message("assistant", "Hi")
    res = client.delete("/messages")
    assert res.status_code == 200
    assert db.get_all_messages() == []
