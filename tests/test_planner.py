import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

import app as app_module
import db
import planner

client = TestClient(app_module.app)


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "planner_test.db"))
    db.init_db()


def test_validate_task_rejects_empty_invalid_and_past():
    today = date(2026, 12, 30)
    assert planner.validate_task("  Study BCNF  ", "2026-12-30", today=today) == (
        "Study BCNF",
        "2026-12-30",
        "",
    )
    assert planner.validate_task("Focus session", "2026-12-30", today=today, remind_at="16:30") == (
        "Focus session",
        "2026-12-30",
        "16:30",
    )
    with pytest.raises(ValueError, match="Invalid reminder time"):
        planner.validate_task("Focus", "2026-12-30", today=today, remind_at="25:99")

    with pytest.raises(ValueError, match="empty"):
        planner.validate_task("   ", "2026-12-31", today=today)

    with pytest.raises(ValueError, match="Invalid due date"):
        planner.validate_task("Read Unit 2", "2026-02-30", today=today)

    with pytest.raises(ValueError, match="past"):
        planner.validate_task("Old task", "2026-12-29", today=today)


def test_proposed_tasks_not_saved_until_approved(monkeypatch):
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    captured = {}

    def fake_ask(messages):
        captured["system"] = messages[0]["content"]
        return json.dumps({
            "reply": "Here is a study plan for DBMS.",
            "memories": [],
            "tasks": [
                {"title": "Review Normalization", "due": tomorrow},
                {"title": "Past task should drop", "due": yesterday},
            ],
        })

    monkeypatch.setattr(app_module, "ask", fake_ask)

    res = client.post("/chat", json={"message": "Plan my DBMS exam preparation"})
    assert res.status_code == 200
    assert f"Today's date: {date.today().isoformat()}" in captured["system"]
    assert res.json()["proposed_tasks"] == [
        {"title": "Review Normalization", "due": tomorrow, "remind_at": ""}
    ]
    # Nothing saved yet!
    assert db.get_all_tasks() == []

    # Approve and save
    save_res = client.post("/tasks", json={"tasks": res.json()["proposed_tasks"]})
    assert save_res.status_code == 200
    tasks = save_res.json()["tasks"]
    assert len(tasks) == 1
    assert tasks[0]["title"] == "Review Normalization"
    assert tasks[0]["done"] is False

    # Toggle done
    tid = tasks[0]["id"]
    toggle_res = client.patch(f"/tasks/{tid}/toggle")
    assert toggle_res.status_code == 200
    assert toggle_res.json()["task"]["done"] is True

    # Delete task
    del_res = client.delete(f"/tasks/{tid}")
    assert del_res.status_code == 200
    assert db.get_all_tasks() == []


def test_post_tasks_rejects_past_date():
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    res = client.post("/tasks", json={"tasks": [{"title": "Late", "due": yesterday}]})
    assert res.status_code == 400
