from __future__ import annotations

from typing import Any

from robot_core.persistence.repositories.base import SQLiteRepository


class SchedulerStateRepository(SQLiteRepository):
    def save(self, value: Any) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO scheduled_state(key, value, updated_at)
                VALUES('tasks', ?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                """,
                (self.dumps(value), self.now()),
            )

    def load(self, default: Any = None) -> Any:
        row = self.conn.execute("SELECT value FROM scheduled_state WHERE key='tasks'").fetchone()
        return self.loads(row["value"], default) if row else default
