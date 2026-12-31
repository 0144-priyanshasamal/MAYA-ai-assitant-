import pytest
from fastapi.testclient import TestClient

import app as app_module
import email_reader

client = TestClient(app_module.app)


def test_fetch_recent_emails_missing_settings():
    with pytest.raises(email_reader.EmailReaderError, match="Missing email settings"):
        email_reader.fetch_recent_emails()


def test_fetch_recent_emails_success(monkeypatch):
    monkeypatch.setenv("IMAP_HOST", "imap.example.com")
    monkeypatch.setenv("IMAP_USER", "student@example.com")
    monkeypatch.setenv("IMAP_PASSWORD", "app-pass")

    raw_email = (
        b"From: Professor <prof@uni.edu>\r\n"
        b"Subject: DBMS Exam Schedule\r\n"
        b"Date: Wed, 30 Dec 2026 10:00:00 +0530\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n"
        b"\r\n"
        b"Your DBMS exam is next Monday at 9 AM."
    )

    class FakeIMAP:
        def __init__(self, host, port, timeout=None):
            assert host == "imap.example.com"
            assert port == 993

        def login(self, user, password):
            assert user == "student@example.com"
            assert password == "app-pass"

        def select(self, mailbox, readonly=False):
            assert mailbox == "INBOX"
            assert readonly is True

        def search(self, charset, criterion):
            return ("OK", [b"1"])

        def fetch(self, msg_id, parts):
            return ("OK", [(b"1 (BODY[] {123})", raw_email)])

        def logout(self):
            return ("BYE", [])

    monkeypatch.setattr(email_reader.imaplib, "IMAP4_SSL", FakeIMAP)
    emails = email_reader.fetch_recent_emails(limit=5)
    assert len(emails) == 1
    assert emails[0]["from"] == "Professor <prof@uni.edu>"
    assert emails[0]["subject"] == "DBMS Exam Schedule"
    assert "next Monday at 9 AM" in emails[0]["snippet"]


def test_emails_endpoint(monkeypatch):
    monkeypatch.setattr(
        email_reader,
        "fetch_recent_emails",
        lambda limit=5: [{"from": "a@b.com", "subject": "Hi", "date": "today", "snippet": "Hello"}],
    )
    res = client.get("/emails?limit=5")
    assert res.status_code == 200
    assert res.json()["emails"][0]["subject"] == "Hi"


def test_draft_email_endpoint(monkeypatch):
    monkeypatch.setattr(
        app_module,
        "ask",
        lambda _msgs: '{"to": "prof@uni.edu", "subject": "Leave Request", "body": "Dear Professor, I need leave tomorrow."}',
    )
    res = client.post(
        "/emails/draft",
        json={"instruction": "Draft an email to prof@uni.edu requesting leave tomorrow"},
    )
    assert res.status_code == 200
    assert res.json()["draft"]["subject"] == "Leave Request"
    assert "Dear Professor" in res.json()["reply"]
