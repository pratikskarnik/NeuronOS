"""
SQLite-backed task history log.

Table schema (auto-created):
  tasks (id, task TEXT, result TEXT, tools_used TEXT, created_at TEXT)

This is intentionally simple: no ORM, just raw sqlite3 so there are zero
external dependencies and it works out of the box.
"""
import json
import logging
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


def _get_conn(sqlite_path: str) -> sqlite3.Connection:
    """Open (or create) the SQLite database and ensure the tasks table exists."""
    os.makedirs(os.path.dirname(os.path.abspath(sqlite_path)), exist_ok=True)
    conn = sqlite3.connect(sqlite_path)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            task        TEXT NOT NULL,
            result      TEXT,
            tools_used  TEXT DEFAULT '[]',
            created_at  TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.commit()
    return conn


def log_task(task: str, result: str, tools_used: list[str], sqlite_path: str) -> bool:
    """Insert a completed task record. Returns True on success."""
    try:
        conn = _get_conn(sqlite_path)
        conn.execute(
            "INSERT INTO tasks (task, result, tools_used) VALUES (?, ?, ?)",
            (task, result, json.dumps(tools_used)),
        )
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        logger.error(f"log_task() failed: {e}")
        return False


def get_task_history(limit: int, sqlite_path: str) -> list[dict[str, Any]]:
    """Return the most recent `limit` task records, newest first."""
    try:
        conn = _get_conn(sqlite_path)
        rows = conn.execute(
            "SELECT * FROM tasks ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        conn.close()
        return [
            {
                "id": r["id"],
                "task": r["task"],
                "result": r["result"],
                "tools_used": json.loads(r["tools_used"] or "[]"),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    except Exception as e:
        logger.error(f"get_task_history() failed: {e}")
        return []
