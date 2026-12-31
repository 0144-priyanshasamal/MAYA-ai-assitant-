from datetime import date
import re


def validate_remind_time(remind_at: str) -> str:
    """Validate optional HH:MM (24-hour) reminder time."""
    clean = (remind_at or "").strip()
    if not clean:
        return ""
    if not re.match(r"^(?:[01]\d|2[0-3]):[0-5]\d$", clean):
        raise ValueError(f"Invalid reminder time '{clean}'. Use HH:MM (24-hour).")
    return clean


def validate_task(
    title: str, due: str, today: date | None = None, remind_at: str = ""
) -> tuple[str, str, str]:
    """Validate a task title, YYYY-MM-DD due date, and optional HH:MM reminder."""
    clean_title = title.strip()
    if not clean_title:
        raise ValueError("Task title cannot be empty.")

    raw_due = due.strip()
    try:
        parsed_due = date.fromisoformat(raw_due)
    except ValueError as exc:
        raise ValueError(f"Invalid due date '{raw_due}'. Use YYYY-MM-DD.") from exc

    ref_today = today or date.today()
    if parsed_due < ref_today:
        raise ValueError(f"Due date '{raw_due}' cannot be in the past.")

    clean_time = validate_remind_time(remind_at)
    return clean_title, parsed_due.isoformat(), clean_time


def filter_valid_proposals(raw_tasks: list[dict], today: date | None = None) -> list[dict]:
    """Keep only valid, non-past proposed tasks from the model."""
    valid = []
    for item in raw_tasks:
        try:
            title, due, remind_at = validate_task(
                item.get("title", ""),
                item.get("due", ""),
                today=today,
                remind_at=item.get("remind_at", ""),
            )
            valid.append({"title": title, "due": due, "remind_at": remind_at})
        except ValueError:
            continue
    return valid


def format_tasks_for_prompt(tasks: list[dict]) -> str:
    """Format existing saved tasks for inclusion in the system prompt."""
    if not tasks:
        return "None yet."
    lines = []
    for task in tasks:
        status = "done" if task["done"] else "open"
        at_part = f" at {task['remind_at']}" if task.get("remind_at") else ""
        lines.append(f"- [{status}] {task['title']} (due {task['due']}{at_part})")
    return "\n".join(lines)
