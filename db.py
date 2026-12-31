import os
import sqlite3
from datetime import datetime, timezone


def get_db_path() -> str:
    return os.getenv("DB_PATH", "assistant.db")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    return conn


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                text TEXT NOT NULL,
                created TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL UNIQUE,
                created TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                due TEXT NOT NULL,
                done INTEGER NOT NULL DEFAULT 0,
                remind_at TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doc TEXT NOT NULL,
                page INTEGER NOT NULL,
                text TEXT NOT NULL,
                embedding TEXT
            );
            """
        )
        cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(chunks)").fetchall()
        }
        if "embedding" not in cols:
            conn.execute("ALTER TABLE chunks ADD COLUMN embedding TEXT")
        task_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(tasks)").fetchall()
        }
        if "remind_at" not in task_cols:
            conn.execute("ALTER TABLE tasks ADD COLUMN remind_at TEXT NOT NULL DEFAULT ''")


def add_message(role: str, text: str) -> int:
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO messages (role, text, created) VALUES (?, ?, ?)",
            (role, text, _utc_now()),
        )
        return int(cursor.lastrowid)


def get_recent_messages(limit: int = 10) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, role, text, created FROM messages ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(row) for row in reversed(rows)]


def get_all_messages() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, role, text, created FROM messages ORDER BY id ASC"
        ).fetchall()
    return [dict(row) for row in rows]


def clear_messages() -> int:
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM messages")
        return int(cursor.rowcount)


def add_memory(text: str) -> bool:
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO memories (text, created) VALUES (?, ?)",
            (text, _utc_now()),
        )
        return cursor.rowcount > 0


def delete_memory(memory_id: int) -> bool:
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        return cursor.rowcount > 0


def get_all_memories() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, text, created FROM memories ORDER BY id ASC"
        ).fetchall()
    return [dict(row) for row in rows]


def get_all_tasks() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, title, due, done, remind_at FROM tasks ORDER BY id ASC"
        ).fetchall()
    return [
        {
            "id": row["id"],
            "title": row["title"],
            "due": row["due"],
            "done": bool(row["done"]),
            "remind_at": row["remind_at"] or "",
        }
        for row in rows
    ]


def add_task(title: str, due: str, remind_at: str = "") -> dict:
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO tasks (title, due, done, remind_at) VALUES (?, ?, 0, ?)",
            (title, due, remind_at),
        )
        task_id = int(cursor.lastrowid)
    return {"id": task_id, "title": title, "due": due, "done": False, "remind_at": remind_at}


def toggle_task(task_id: int) -> dict | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, title, due, done, remind_at FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        if row is None:
            return None
        new_done = 0 if row["done"] else 1
        conn.execute("UPDATE tasks SET done = ? WHERE id = ?", (new_done, task_id))
    return {
        "id": row["id"],
        "title": row["title"],
        "due": row["due"],
        "done": bool(new_done),
        "remind_at": row["remind_at"] or "",
    }


def delete_task(task_id: int) -> bool:
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        return cursor.rowcount > 0


def get_documents() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT doc, COUNT(*) AS chunk_count FROM chunks GROUP BY doc ORDER BY doc ASC"
        ).fetchall()
    return [dict(row) for row in rows]


def replace_document_chunks(
    doc: str, chunks: list[tuple[int, str, str | None]]
) -> int:
    with get_connection() as conn:
        conn.execute("DELETE FROM chunks WHERE doc = ?", (doc,))
        conn.executemany(
            "INSERT INTO chunks (doc, page, text, embedding) VALUES (?, ?, ?, ?)",
            [(doc, page, text, emb) for page, text, emb in chunks],
        )
    return len(chunks)


def get_all_chunks() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, doc, page, text, embedding FROM chunks ORDER BY id ASC"
        ).fetchall()
    return [dict(row) for row in rows]


def delete_document(doc: str) -> int:
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM chunks WHERE doc = ?", (doc,))
        return int(cursor.rowcount)


def get_state() -> dict:
    return {
        "messages": get_all_messages(),
        "memories": get_all_memories(),
        "tasks": get_all_tasks(),
        "documents": get_documents(),
    }
