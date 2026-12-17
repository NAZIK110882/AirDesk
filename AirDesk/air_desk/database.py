"""Журнал сесій і жестів у SQLite без збереження відео чи кадрів."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

from .domain import ActionEvent


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class SessionRepository:
    def __init__(self, database_path: Path):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path, timeout=5)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at TEXT NOT NULL,
                    ended_at TEXT,
                    source TEXT NOT NULL,
                    frames INTEGER NOT NULL DEFAULT 0,
                    actions INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id INTEGER,
                    created_at TEXT NOT NULL,
                    gesture TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details TEXT NOT NULL,
                    simulated INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY(session_id) REFERENCES sessions(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_events_session
                    ON events(session_id);
                CREATE INDEX IF NOT EXISTS idx_events_gesture
                    ON events(gesture);
                """
            )

    def start_session(self, source: str) -> int:
        with self._connection() as connection:
            cursor = connection.execute(
                "INSERT INTO sessions(started_at, source) VALUES (?, ?)",
                (_now(), source),
            )
            return int(cursor.lastrowid)

    def finish_session(self, session_id: int, frames: int, actions: int) -> None:
        with self._connection() as connection:
            connection.execute(
                "UPDATE sessions SET ended_at = ?, frames = ?, actions = ? WHERE id = ?",
                (_now(), frames, actions, session_id),
            )

    def log_event(self, session_id: int | None, event: ActionEvent) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO events(
                    session_id, created_at, gesture, action, details, simulated
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    _now(),
                    event.gesture.value,
                    event.action,
                    event.details,
                    int(event.simulated),
                ),
            )

    def recent_events(self, limit: int = 30) -> list[dict]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT created_at, gesture, action, details, simulated
                FROM events ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def gesture_stats(self) -> list[tuple[str, int]]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT gesture, COUNT(*) AS amount
                FROM events
                GROUP BY gesture
                ORDER BY amount DESC, gesture ASC
                """
            ).fetchall()
            return [(row["gesture"], int(row["amount"])) for row in rows]

    def summary(self) -> dict[str, int]:
        with self._connection() as connection:
            sessions = connection.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
            events = connection.execute("SELECT COUNT(*) FROM events").fetchone()[0]
            screenshots = connection.execute(
                "SELECT COUNT(*) FROM events WHERE action = 'screenshot' AND simulated = 0"
            ).fetchone()[0]
            return {
                "sessions": int(sessions),
                "events": int(events),
                "screenshots": int(screenshots),
            }

    def clear_history(self) -> None:
        with self._connection() as connection:
            connection.execute("DELETE FROM events")
            connection.execute("DELETE FROM sessions")
