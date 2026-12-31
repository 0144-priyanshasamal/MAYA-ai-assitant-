import pytest
from fastapi.testclient import TestClient

import app as app_module
import launcher

client = TestClient(app_module.app)


def test_open_target_rejects_unlisted_command():
    with pytest.raises(ValueError, match="not in the allowed list"):
        launcher.open_target("cmd && whoami")


def test_open_target_opens_whitelisted_url(monkeypatch):
    opened = []
    monkeypatch.setattr(launcher, "_find_browser_exe", lambda: None)
    monkeypatch.setattr(launcher.webbrowser, "open", lambda url: opened.append(url))

    msg = launcher.open_target("YouTube")
    assert msg == "Opening YouTube."
    assert opened == ["https://www.youtube.com"]

    assert launcher.open_target("linkedin") == "Opening LinkedIn."
    assert launcher.open_target("instagram") == "Opening Instagram."
    assert opened[-2:] == ["https://www.linkedin.com", "https://www.instagram.com"]


def test_open_target_launches_whitelisted_app(monkeypatch):
    launched = []
    monkeypatch.setattr(
        launcher.subprocess,
        "Popen",
        lambda args, shell=False: launched.append((args, shell)),
    )

    msg = launcher.open_target("notepad")
    assert msg == "Opening Notepad."
    assert launched[0][1] is False


def test_launch_endpoint(monkeypatch):
    monkeypatch.setattr(launcher, "open_target", lambda target: f"Opening {target}.")
    ok_res = client.post("/launch", json={"target": "github"})
    assert ok_res.status_code == 200
    assert ok_res.json()["reply"] == "Opening github."

    # Restore real open_target to verify 400 on unlisted target
    monkeypatch.undo()
    bad_res = client.post("/launch", json={"target": "powershell"})
    assert bad_res.status_code == 400


def test_close_target_rejects_unlisted_and_closes_whitelisted(monkeypatch):
    with pytest.raises(ValueError, match="Cannot close"):
        launcher.close_target("explorer")

    class FakeProc:
        returncode = 0

    calls = []

    def fake_run(args, shell=False, capture_output=False, text=False):
        calls.append((args, shell))
        return FakeProc()

    monkeypatch.setattr(launcher.subprocess, "run", fake_run)
    assert launcher.close_target("notepad") == "Closed Notepad."
    assert calls[0] == (["taskkill", "/IM", "notepad.exe", "/F"], False)

    monkeypatch.setattr(launcher, "_close_tab_by_title", lambda label: label == "LinkedIn")
    assert launcher.close_target("linked in") == "Closed LinkedIn."


def test_close_endpoint(monkeypatch):
    monkeypatch.setattr(launcher, "close_target", lambda target: f"Closed {target}.")
    ok_res = client.post("/close", json={"target": "notepad"})
    assert ok_res.status_code == 200
    assert ok_res.json()["reply"] == "Closed notepad."


def test_search_site_youtube_and_linkedin_jobs(monkeypatch):
    opened = []
    monkeypatch.setattr(launcher.webbrowser, "open", lambda url: opened.append(url))

    msg1 = launcher.search_site("friends ep 1", "youtube")
    assert msg1 == "Searching YouTube for friends ep 1."
    assert opened[-1] == "https://www.youtube.com/results?search_query=friends+ep+1"

    msg2 = launcher.search_site("jobs on analyst trainee", "linked in")
    assert "analyst trainee" in msg2.lower()
    assert "linkedin.com/jobs/search/?keywords=analyst+trainee" in opened[-1]


def test_search_endpoint(monkeypatch):
    monkeypatch.setattr(launcher, "search_site", lambda q, s: f"Searching {s} for {q}.")
    res = client.post("/search", json={"query": "python", "site": "github"})
    assert res.status_code == 200
    assert res.json()["reply"] == "Searching github for python."
