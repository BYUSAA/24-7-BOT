"""SQLite persistence for runtime state and events."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS runtime_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    status TEXT NOT NULL,
                    heartbeat_at TEXT,
                    cycle_count INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT,
                    updated_at TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    level TEXT NOT NULL,
                    message TEXT NOT NULL
                )
            """)
            connection.execute("""
                INSERT OR IGNORE INTO runtime_state
                    (id, status, heartbeat_at, cycle_count, last_error, updated_at)
                VALUES (1, 'starting', NULL, 0, NULL, ?)
            """, (utc_now(),))

    def set_status(self, status: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "UPDATE runtime_state SET status = ?, updated_at = ? WHERE id = 1",
                (status, utc_now()),
            )

    def record_heartbeat(self) -> None:
        now = utc_now()
        with self._connect() as connection:
            connection.execute("""
                UPDATE runtime_state
                SET status = 'running', heartbeat_at = ?, cycle_count = cycle_count + 1,
                    last_error = NULL, updated_at = ?
                WHERE id = 1
            """, (now, now))

    def record_error(self, message: str) -> None:
        now = utc_now()
        safe_message = message[:1000]
        with self._connect() as connection:
            connection.execute(
                "UPDATE runtime_state SET last_error = ?, updated_at = ? WHERE id = 1",
                (safe_message, now),
            )
        self.add_event("ERROR", safe_message)

    def add_event(self, level: str, message: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO events (created_at, level, message) VALUES (?, ?, ?)",
                (utc_now(), level[:20].upper(), message[:1000]),
            )

    def get_state(self) -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT status, heartbeat_at, cycle_count, last_error, updated_at "
                "FROM runtime_state WHERE id = 1"
            ).fetchone()
        if row is None:
            raise RuntimeError("Runtime state is not initialized")
        return dict(row)

    def list_events(self, limit: int = 50) -> list[dict[str, Any]]:
        bounded_limit = max(1, min(limit, 200))
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, created_at, level, message FROM events "
                "ORDER BY id DESC LIMIT ?",
                (bounded_limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def check(self) -> bool:
        try:
            with self._connect() as connection:
                connection.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error:
            return False
