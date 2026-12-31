from fastapi.testclient import TestClient

import app as app_module
import db

client = TestClient(app_module.app)


def test_init_db_creates_tables(tmp_path, monkeypatch):
    db_file = tmp_path / "test.db"
    monkeypatch.setenv("DB_PATH", str(db_file))
    db.init_db()

    with db.get_connection() as conn:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    table_names = {row["name"] for row in rows}
    assert {"messages", "memories", "tasks", "chunks"}.issubset(table_names)


def test_recent_messages_returns_last_10_in_order(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    db.init_db()

    for i in range(12):
        db.add_message("user", f"msg-{i}")

    recent = db.get_recent_messages(limit=10)
    assert len(recent) == 10
    assert [m["text"] for m in recent] == [f"msg-{i}" for i in range(2, 12)]


def test_get_state_endpoint(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    db.init_db()
    db.add_message("user", "Hi")
    db.add_message("assistant", "Hello!")

    response = client.get("/state")
    assert response.status_code == 200
    data = response.json()
    assert len(data["messages"]) == 2
    assert data["messages"][0]["text"] == "Hi"
    assert data["memories"] == []
    assert data["tasks"] == []
    assert data["documents"] == []
