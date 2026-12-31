from datetime import date, datetime, timedelta, timezone
import os

import requests


class GoogleCalendarError(Exception):
    """Raised when Google Calendar configuration or API sync fails."""


def escape_ics_text(text: str) -> str:
    """Escape special characters for RFC 5545 TEXT values."""
    escaped = text.replace("\\", "\\\\")
    escaped = escaped.replace("\r\n", "\n").replace("\r", "\n")
    escaped = escaped.replace("\n", "\\n")
    escaped = escaped.replace(";", "\\;").replace(",", "\\,")
    return escaped


def build_ics(tasks: list[dict], dtstamp: str | None = None) -> str:
    """Build an iCalendar (.ics) string with all-day events for open tasks."""
    stamp = dtstamp or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//AI Study Assistant//EN",
        "CALSCALE:GREGORIAN",
    ]

    for task in tasks:
        if task.get("done"):
            continue
        start_date = date.fromisoformat(task["due"])
        end_date = start_date + timedelta(days=1)
        uid = f"task-{task['id']}@study-assistant.local"
        summary = escape_ics_text(task["title"])
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{start_date.strftime('%Y%m%d')}",
            f"DTEND;VALUE=DATE:{end_date.strftime('%Y%m%d')}",
            f"SUMMARY:{summary}",
            "END:VEVENT",
        ])

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def push_tasks_to_google_calendar(
    tasks: list[dict], timeout: float = 15.0
) -> list[dict]:
    """Create all-day Google Calendar events for open tasks via REST API."""
    open_tasks = [t for t in tasks if not t.get("done")]
    if not open_tasks:
        return []

    token = os.getenv("GOOGLE_CALENDAR_ACCESS_TOKEN", "").strip()
    calendar_id = os.getenv("GOOGLE_CALENDAR_ID", "primary").strip() or "primary"
    if not token:
        raise GoogleCalendarError(
            "Missing GOOGLE_CALENDAR_ACCESS_TOKEN in .env."
        )

    url = f"https://www.googleapis.com/calendar/v3/calendars/{calendar_id}/events"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    created = []
    for task in open_tasks:
        start_date = date.fromisoformat(task["due"])
        end_date = start_date + timedelta(days=1)
        payload = {
            "summary": task["title"],
            "start": {"date": start_date.isoformat()},
            "end": {"date": end_date.isoformat()},
        }
        try:
            res = requests.post(url, headers=headers, json=payload, timeout=timeout)
        except requests.Timeout as exc:
            raise GoogleCalendarError("Google Calendar request timed out.") from exc
        except requests.RequestException as exc:
            raise GoogleCalendarError(
                f"Network error contacting Google Calendar: {exc}"
            ) from exc

        if res.status_code in (401, 403):
            raise GoogleCalendarError(
                "Google Calendar authorization failed. Refresh GOOGLE_CALENDAR_ACCESS_TOKEN in .env."
            )
        if res.status_code >= 400:
            raise GoogleCalendarError(
                f"Google Calendar API error ({res.status_code}): {res.text[:200]}"
            )

        data = res.json()
        created.append({
            "task_id": task["id"],
            "title": task["title"],
            "event_id": data.get("id", ""),
            "htmlLink": data.get("htmlLink", ""),
        })

    return created
