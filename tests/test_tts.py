from fastapi.testclient import TestClient

import app as app_module

client = TestClient(app_module.app)


def test_tts_rejects_empty_text():
    res = client.post("/tts", json={"text": "   "})
    assert res.status_code == 400


def test_tts_returns_mp3_audio(monkeypatch):
    class FakeCommunicate:
        def __init__(self, text, voice):
            assert text == "Hello, Maya is online."
            assert voice == "en-GB-SoniaNeural"

        async def stream(self):
            yield {"type": "audio", "data": b"ID3fake-mp3-bytes"}

    monkeypatch.setattr(app_module.edge_tts, "Communicate", FakeCommunicate)
    res = client.post("/tts", json={"text": "**Hello**, Maya is online."})
    assert res.status_code == 200
    assert res.headers["content-type"] == "audio/mpeg"
    assert res.content == b"ID3fake-mp3-bytes"
