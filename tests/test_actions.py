import pytest
from fastapi.testclient import TestClient

import actions
import app as app_module
import db

client = TestClient(app_module.app)


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "actions_test.db"))
    db.init_db()


def test_escape_ics_text():
    raw = "DBMS, Unit 2; BCNF\\3NF\nReview"
    assert actions.escape_ics_text(raw) == "DBMS\\, Unit 2\\; BCNF\\\\3NF\\nReview"


def test_build_ics_only_open_tasks_with_crlf_and_stable_uid():
    tasks = [
        {"id": 1, "title": "Study, DBMS", "due": "2026-12-31", "done": False},
        {"id": 2, "title": "Finished Task", "due": "2026-12-31", "done": True},
    ]
    ics = actions.build_ics(tasks, dtstamp="20261230T100000Z")

    assert "\r\n" in ics
    assert "UID:task-1@study-assistant.local\r\n" in ics
    assert "DTSTART;VALUE=DATE:20261231\r\n" in ics
    assert "DTEND;VALUE=DATE:20270101\r\n" in ics
    assert "SUMMARY:Study\\, DBMS\r\n" in ics
    assert "Finished Task" not in ics


def test_calendar_ics_endpoint():
    db.add_task("Revise SQL Joins", "2026-12-31")
    res = client.get("/calendar.ics")
    assert res.status_code == 200
    assert "text/calendar" in res.headers["content-type"]
    assert "study-tasks.ics" in res.headers["content-disposition"]
    assert "SUMMARY:Revise SQL Joins\r\n" in res.text


def test_google_calendar_sync_requires_token(monkeypatch):
    monkeypatch.delenv("GOOGLE_CALENDAR_ACCESS_TOKEN", raising=False)
    db.add_task("Revise BCNF", "2026-12-31")
    res = client.post("/calendar/google/sync")
    assert res.status_code == 502
    assert "GOOGLE_CALENDAR_ACCESS_TOKEN" in res.json()["detail"]


def test_google_calendar_sync_pushes_only_open_tasks(monkeypatch):
    monkeypatch.setenv("GOOGLE_CALENDAR_ACCESS_TOKEN", "ya29.fake-token")
    t1 = db.add_task("Revise BCNF", "2026-12-31")
    t2 = db.add_task("Done Task", "2026-12-31")
    db.toggle_task(t2["id"])

    posted = []

    class FakeResp:
        status_code = 200
        text = ""

        def json(self):
            return {"id": "evt-1", "htmlLink": "https://calendar.google.com/event?eid=1"}

    def fake_post(url, headers, json, timeout):
        posted.append((url, headers["Authorization"], json))
        return FakeResp()

    monkeypatch.setattr(actions.requests, "post", fake_post)

    res = client.post("/calendar/google/sync")
    assert res.status_code == 200
    created = res.json()["created"]
    assert len(created) == 1
    assert created[0]["task_id"] == t1["id"]
    assert posted[0][1] == "Bearer ya29.fake-token"
    assert posted[0][2] == {
        "summary": "Revise BCNF",
        "start": {"date": "2026-12-31"},
        "end": {"date": "2027-01-01"},
    }


def test_plan_pdf_endpoint():
    db.add_task("Deep Work Session", "2026-12-31", remind_at="16:30")
    res = client.get("/plan.pdf?plan_text=Focus%20on%20backend%20project")
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF")
