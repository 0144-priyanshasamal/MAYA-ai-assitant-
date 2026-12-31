import pytest
import requests

import llm


class FakeResponse:
    def __init__(self, status_code, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


def _set_valid_env(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://example.com/v1")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MODEL", "test-model")


def test_ask_missing_settings(monkeypatch):
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)

    with pytest.raises(llm.LLMError, match="Missing LLM settings"):
        llm.ask([{"role": "user", "content": "Hi"}])


def test_ask_success(monkeypatch):
    _set_valid_env(monkeypatch)

    def fake_post(url, headers, json, timeout):
        assert url == "https://example.com/v1/chat/completions"
        assert headers["Authorization"] == "Bearer test-key"
        assert json["model"] == "test-model"
        assert timeout == 30.0
        return FakeResponse(
            200,
            {"choices": [{"message": {"content": "  Hello back!  "}}]},
        )

    monkeypatch.setattr(requests, "post", fake_post)
    reply = llm.ask([{"role": "user", "content": "Hi"}])
    assert reply == "Hello back!"


def test_ask_rate_limit(monkeypatch):
    _set_valid_env(monkeypatch)

    def fake_post(url, headers, json, timeout):
        return FakeResponse(429, text="Too many requests")

    monkeypatch.setattr(requests, "post", fake_post)
    with pytest.raises(llm.LLMError, match="rate limit"):
        llm.ask([{"role": "user", "content": "Hi"}])


def test_ask_timeout(monkeypatch):
    _set_valid_env(monkeypatch)

    def fake_post(url, headers, json, timeout):
        raise requests.Timeout("timed out")

    monkeypatch.setattr(requests, "post", fake_post)
    with pytest.raises(llm.LLMError, match="timed out"):
        llm.ask([{"role": "user", "content": "Hi"}])


def test_ask_network_error(monkeypatch):
    _set_valid_env(monkeypatch)

    def fake_post(url, headers, json, timeout):
        raise requests.ConnectionError("DNS failed")

    monkeypatch.setattr(requests, "post", fake_post)
    with pytest.raises(llm.LLMError, match="Network error"):
        llm.ask([{"role": "user", "content": "Hi"}])


def test_ask_retries_once_on_503(monkeypatch):
    _set_valid_env(monkeypatch)
    monkeypatch.setattr(llm.time, "sleep", lambda _s: None)
    calls = {"count": 0}

    def fake_post(url, headers, json, timeout):
        calls["count"] += 1
        if calls["count"] == 1:
            return FakeResponse(503, text="Temporary spike")
        return FakeResponse(200, {"choices": [{"message": {"content": "Recovered!"}}]})

    monkeypatch.setattr(requests, "post", fake_post)
    assert llm.ask([{"role": "user", "content": "Hi"}]) == "Recovered!"
    assert calls["count"] == 2
