"""SQLite persistence and append-only audit trail for official notice review."""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_DATABASE_PATH = Path(__file__).resolve().parents[1] / "data" / "bharatlm.sqlite3"


def database_path() -> Path:
    return Path(os.getenv("BHARATLM_DATABASE_PATH", str(DEFAULT_DATABASE_PATH))).expanduser()


def _connect() -> sqlite3.Connection:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA busy_timeout = 10000")
    return connection


@contextmanager
def _database():
    connection = _connect()
    try:
        yield connection
        if connection.in_transaction:
            connection.commit()
    except Exception:
        if connection.in_transaction:
            connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database() -> None:
    """Create the schema idempotently; safe to call during application startup."""
    with _database() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS notices (
                notice_id TEXT PRIMARY KEY,
                payload_json TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('candidate', 'approved', 'rejected')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_notices_status_updated
                ON notices(status, updated_at DESC);
            CREATE TABLE IF NOT EXISTS notice_audit (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                notice_id TEXT NOT NULL REFERENCES notices(notice_id),
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                from_status TEXT,
                to_status TEXT NOT NULL,
                note TEXT,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_notice_audit_notice
                ON notice_audit(notice_id, event_id);
            """
        )


def create_candidate(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    initialize_database()
    notice_id = str(payload["notice_id"])
    now = datetime.now(timezone.utc).isoformat()
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    with _connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            "INSERT INTO notices(notice_id, payload_json, status, created_at, updated_at) VALUES (?, ?, 'candidate', ?, ?)",
            (notice_id, serialized, now, now),
        )
        connection.execute(
            """INSERT INTO notice_audit(notice_id, actor, action, from_status, to_status, note, created_at)
               VALUES (?, ?, 'candidate_created', NULL, 'candidate', NULL, ?)""",
            (notice_id, actor, now),
        )
    return get_notice(notice_id)  # type: ignore[return-value]


def get_notice(notice_id: str) -> dict[str, Any] | None:
    initialize_database()
    with _connect() as connection:
        row = connection.execute(
            "SELECT notice_id, payload_json, status, created_at, updated_at FROM notices WHERE notice_id = ?",
            (notice_id,),
        ).fetchone()
    if row is None:
        return None
    return {
        "notice_id": row["notice_id"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "notice": json.loads(row["payload_json"]),
    }


def list_notices(status: str | None = None) -> list[dict[str, Any]]:
    initialize_database()
    with _connect() as connection:
        if status is None:
            rows = connection.execute(
                "SELECT notice_id, payload_json, status, created_at, updated_at FROM notices ORDER BY updated_at DESC"
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT notice_id, payload_json, status, created_at, updated_at FROM notices WHERE status = ? ORDER BY updated_at DESC",
                (status,),
            ).fetchall()
    return [
        {
            "notice_id": row["notice_id"],
            "status": row["status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "notice": json.loads(row["payload_json"]),
        }
        for row in rows
    ]


def set_review(
    notice_id: str,
    payload: dict[str, Any],
    *,
    expected_status: str,
    new_status: str,
    actor: str,
    note: str | None = None,
) -> dict[str, Any] | None:
    """Atomically update a notice and append its audit event."""
    initialize_database()
    now = datetime.now(timezone.utc).isoformat()
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    with _connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT status FROM notices WHERE notice_id = ?", (notice_id,)
        ).fetchone()
        if row is None:
            return None
        if row["status"] != expected_status:
            raise ValueError(f"Notice status changed: expected {expected_status}, found {row['status']}")
        connection.execute(
            "UPDATE notices SET payload_json = ?, status = ?, updated_at = ? WHERE notice_id = ?",
            (serialized, new_status, now, notice_id),
        )
        connection.execute(
            """INSERT INTO notice_audit(notice_id, actor, action, from_status, to_status, note, created_at)
               VALUES (?, ?, 'review_decision', ?, ?, ?, ?)""",
            (notice_id, actor, expected_status, new_status, note, now),
        )
    return get_notice(notice_id)


def list_audit_events(notice_id: str) -> list[dict[str, Any]]:
    initialize_database()
    with _connect() as connection:
        rows = connection.execute(
            """SELECT event_id, actor, action, from_status, to_status, note, created_at
               FROM notice_audit WHERE notice_id = ? ORDER BY event_id""",
            (notice_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def published_notices() -> list[dict[str, Any]]:
    return list_notices("approved")
