import pytest
from fastapi.testclient import TestClient

import app as app_module
import db
import llm

client = TestClient(app_module.app)


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "vision_test.db"))
    db.init_db()


def test_ask_vision_rejects_non_image_url():
    with pytest.raises(llm.LLMError, match="Invalid image format"):
        llm.ask_vision("https://example.com/not-data-url.jpg")


def test_vision_endpoint_scans_and_persists(monkeypatch):
    def fake_ask_vision(image_data_url: str, prompt: str):
        assert image_data_url.startswith("data:image/jpeg;base64,")
        assert "What is this" in prompt
        return "That is a black wireless mouse."

    monkeypatch.setattr(app_module, "ask_vision", fake_ask_vision)

    res = client.post(
        "/vision",
        json={
            "image_data_url": "data:image/jpeg;base64,AAAA",
            "prompt": "What is this?",
        },
    )
    assert res.status_code == 200
    assert res.json() == {"reply": "That is a black wireless mouse."}

    msgs = db.get_all_messages()
    assert len(msgs) == 2
    assert msgs[0]["text"] == "[Vision Scan] What is this?"
    assert msgs[1]["text"] == "That is a black wireless mouse."


def test_vision_endpoint_rejects_bad_data_url():
    res = client.post(
        "/vision",
        json={"image_data_url": "not-an-image", "prompt": "Scan"},
    )
    assert res.status_code == 400
