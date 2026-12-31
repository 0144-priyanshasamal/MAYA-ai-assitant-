from email import message_from_bytes
from email.header import decode_header
import imaplib
import os
import socket


class EmailReaderError(Exception):
    """Raised when email configuration, login, or IMAP fetch fails."""


def _decode_header_value(raw: str | None) -> str:
    if not raw:
        return ""
    parts = []
    for chunk, encoding in decode_header(raw):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(encoding or "utf-8", errors="replace"))
        else:
            parts.append(chunk)
    return "".join(parts).strip()


def _extract_snippet(msg, max_chars: int = 240) -> str:
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and "attachment" not in str(
                part.get("Content-Disposition", "")
            ):
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    body = payload.decode(charset, errors="replace")
                    break
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            body = payload.decode(charset, errors="replace")

    cleaned = " ".join(body.split())
    if len(cleaned) > max_chars:
        return cleaned[: max_chars - 3] + "..."
    return cleaned


def fetch_recent_emails(limit: int = 5, timeout: float = 15.0) -> list[dict]:
    """Fetch the most recent emails from INBOX in read-only mode."""
    host = os.getenv("IMAP_HOST", "imap.gmail.com").strip() or "imap.gmail.com"
    user = os.getenv("IMAP_USER", "").strip()
    password = os.getenv("IMAP_PASSWORD", "").strip()

    if not user or not password:
        raise EmailReaderError(
            "Missing email settings: set IMAP_USER and IMAP_PASSWORD (App Password) in .env."
        )

    mail = None
    try:
        mail = imaplib.IMAP4_SSL(host, 993, timeout=timeout)
        mail.login(user, password)
        mail.select("INBOX", readonly=True)
        status, data = mail.search(None, "ALL")
        if status != "OK" or not data or not data[0]:
            return []

        ids = data[0].split()
        latest_ids = list(reversed(ids[-limit:]))
        emails = []
        for msg_id in latest_ids:
            fetch_status, msg_data = mail.fetch(msg_id, "(BODY.PEEK[])")
            if fetch_status != "OK" or not msg_data:
                continue
            raw_bytes = None
            for item in msg_data:
                if isinstance(item, tuple) and len(item) >= 2:
                    raw_bytes = item[1]
                    break
            if not raw_bytes:
                continue
            msg = message_from_bytes(raw_bytes)
            emails.append({
                "from": _decode_header_value(msg.get("From")),
                "subject": _decode_header_value(msg.get("Subject")) or "(No subject)",
                "date": _decode_header_value(msg.get("Date")),
                "snippet": _extract_snippet(msg),
            })
        return emails
    except imaplib.IMAP4.error as exc:
        raise EmailReaderError(
            "Email login/fetch failed. Check IMAP_USER and IMAP_PASSWORD (use an App Password for Gmail)."
        ) from exc
    except (OSError, socket.timeout) as exc:
        raise EmailReaderError(f"Network error connecting to email server: {exc}") from exc
    finally:
        if mail is not None:
            try:
                mail.logout()
            except Exception:
                pass
