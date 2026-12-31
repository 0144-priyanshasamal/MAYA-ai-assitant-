import voice_daemon


def test_extract_wake_command():
    assert voice_daemon.extract_wake_command("hello there") is None
    assert voice_daemon.extract_wake_command("Hey Maya, open LinkedIn") == "open LinkedIn"
    assert voice_daemon.extract_wake_command("Maia close LinkedIn") == "close LinkedIn"
    assert voice_daemon.extract_wake_command("Maya") == ""


def test_route_command_launch_close_and_chat(monkeypatch):
    calls = []

    class FakeResp:
        ok = True

        def __init__(self, data):
            self._data = data

        def json(self):
            return self._data

    def fake_post(url, json=None, timeout=15):
        calls.append((url, json))
        if url.endswith("/launch"):
            return FakeResp({"reply": "Opening LinkedIn."})
        if url.endswith("/close"):
            return FakeResp({"reply": "Closed LinkedIn."})
        return FakeResp({"reply": "Hello Ma'am!"})

    monkeypatch.setattr(voice_daemon.requests, "post", fake_post)

    assert voice_daemon.route_command("can you open linked in") == "Opening LinkedIn."
    assert calls[-1][0].endswith("/launch")
    assert calls[-1][1] == {"target": "linked in"}

    assert voice_daemon.route_command("close linked in") == "Closed LinkedIn."
    assert calls[-1][0].endswith("/close")

    assert voice_daemon.route_command("what is BCNF") == "Hello Ma'am!"
    assert calls[-1][0].endswith("/chat")

    monkeypatch.setattr(
        voice_daemon,
        "capture_screen_data_url",
        lambda: "data:image/jpeg;base64,AAAA",
    )
    monkeypatch.setattr(
        voice_daemon.requests,
        "post",
        lambda url, json=None, timeout=35: FakeResp({"reply": "You have VS Code open."})
        if url.endswith("/vision")
        else FakeResp({}),
    )
    assert voice_daemon.route_command("tell me what is on my screen") == "You have VS Code open."
