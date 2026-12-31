import re

import db

_SENSITIVE_PATTERNS = [
    re.compile(r"\b(password|passwd|passphrase|pin|secret|api[_\s-]?key|access[_\s-]?token|private[_\s-]?key)\b", re.IGNORECASE),
    re.compile(r"\b(sk-[A-Za-z0-9_-]{10,}|gsk_[A-Za-z0-9_-]{10,}|AIza[A-Za-z0-9_-]{15,})\b"),
]


def is_sensitive(text: str) -> bool:
    """Return True if text appears to contain a password, API key, or secret."""
    return any(pattern.search(text) for pattern in _SENSITIVE_PATTERNS)


def save_memories(items: list[str]) -> list[str]:
    """Persist non-empty, non-sensitive memory facts into SQLite."""
    saved = []
    for item in items:
        clean = item.strip()
        if not clean or is_sensitive(clean):
            continue
        if db.add_memory(clean):
            saved.append(clean)
    return saved


def format_memories_for_prompt(memories: list[dict]) -> str:
    """Format stored facts for inclusion in the system prompt."""
    if not memories:
        return "None yet."
    return "\n".join(f"- {m['text']}" for m in memories)
