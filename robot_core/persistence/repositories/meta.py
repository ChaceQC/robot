from __future__ import annotations

from typing import Any

from robot_core.persistence.repositories.base import SQLiteRepository


class MetaRepository(SQLiteRepository):
    def get(self, key: str, default: str | None = None) -> str | None:
        row = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set(self, key: str, value: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )


class KeyValueRepository(SQLiteRepository):
    def get(self, namespace: str, key: str, default: Any = None) -> Any:
        row = self.conn.execute(
            "SELECT value FROM kv_store WHERE namespace=? AND key=?",
            (namespace, key),
        ).fetchone()
        return self.loads(row["value"], default) if row else default

    def set(self, namespace: str, key: str, value: Any) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO kv_store(namespace, key, value, updated_at)
                VALUES(?, ?, ?, ?)
                ON CONFLICT(namespace, key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                """,
                (namespace, key, self.dumps(value), self.now()),
            )
