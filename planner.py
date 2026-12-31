from datetime import date


def validate_task(title: str, due: str, today: date | None = None) -> tuple[str, str]:
    """Validate a task title and YYYY-MM-DD due date (not in the past)."""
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

    return clean_title, parsed_due.isoformat()


def filter_valid_proposals(raw_tasks: list[dict], today: date | None = None) -> list[dict]:
    """Keep only valid, non-past proposed tasks from the model."""
    valid = []
    for item in raw_tasks:
        try:
            title, due = validate_task(item.get("title", ""), item.get("due", ""), today=today)
            valid.append({"title": title, "due": due})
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
        lines.append(f"- [{status}] {task['title']} (due {task['due']})")
    return "\n".join(lines)
