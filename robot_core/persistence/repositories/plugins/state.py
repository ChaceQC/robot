from __future__ import annotations

from typing import Any

from robot_core.persistence.repositories.base import SQLiteRepository


class PluginCoreStateRepository(SQLiteRepository):
    """`plugin_state` 表 Repository。"""

    def get_plugin_state(self, name: str) -> dict[str, Any]:
        row = self.conn.execute(
            "SELECT name, enabled, reload_requested, last_status, last_error, updated_at FROM plugin_state WHERE name=?",
            (name,),
        ).fetchone()
        if row:
            return {
                "name": row["name"],
                "enabled": bool(row["enabled"]),
                "reload_requested": bool(row["reload_requested"]),
                "last_status": row["last_status"],
                "last_error": row["last_error"],
                "updated_at": row["updated_at"],
            }
        self.set_plugin_enabled(name, True)
        return {
            "name": name,
            "enabled": True,
            "reload_requested": False,
            "last_status": "unknown",
            "last_error": "",
            "updated_at": self.now(),
        }

    def set_plugin_enabled(self, name: str, enabled: bool) -> None:
        status = "enabled" if enabled else "disabled"
        with self.lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO plugin_state(name, enabled, reload_requested, last_status, last_error, updated_at)
                VALUES(?, ?, 0, ?, '', ?)
                ON CONFLICT(name) DO UPDATE SET
                    enabled=excluded.enabled,
                    last_status=excluded.last_status,
                    last_error='',
                    updated_at=excluded.updated_at
                """,
                (name, 1 if enabled else 0, status, self.now()),
            )

    def request_plugin_reload(self, name: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO plugin_state(name, enabled, reload_requested, last_status, last_error, updated_at)
                VALUES(?, 1, 1, 'reload_requested', '', ?)
                ON CONFLICT(name) DO UPDATE SET reload_requested=1, updated_at=excluded.updated_at
                """,
                (name, self.now()),
            )

    def clear_plugin_reload(self, name: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "UPDATE plugin_state SET reload_requested=0, updated_at=? WHERE name=?",
                (self.now(), name),
            )

    def update_plugin_status(self, name: str, status: str, error: str = "") -> None:
        state = self.get_plugin_state(name)
        with self.lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO plugin_state(name, enabled, reload_requested, last_status, last_error, updated_at)
                VALUES(?, ?, 0, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    last_status=excluded.last_status,
                    last_error=excluded.last_error,
                    reload_requested=0,
                    updated_at=excluded.updated_at
                """,
                (name, 1 if state["enabled"] else 0, status, error, self.now()),
            )

    def list_plugin_states(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT name, enabled, reload_requested, last_status, last_error, updated_at FROM plugin_state ORDER BY name"
        ).fetchall()
        return [
            {
                "name": row["name"],
                "enabled": bool(row["enabled"]),
                "reload_requested": bool(row["reload_requested"]),
                "last_status": row["last_status"],
                "last_error": row["last_error"],
                "updated_at": row["updated_at"],
            }
            for row in rows
        ]
