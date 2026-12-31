import pytest


@pytest.fixture(autouse=True)
def isolate_from_real_env(monkeypatch):
    """Ensure automated tests never call real LLM, embedding, or Calendar APIs using .env."""
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.setenv("GOOGLE_CALENDAR_ACCESS_TOKEN", "")
    monkeypatch.setenv("IMAP_USER", "")
    monkeypatch.setenv("IMAP_PASSWORD", "")
