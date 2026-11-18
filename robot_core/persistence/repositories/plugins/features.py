from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any

from robot_core.persistence.repositories.base import DumpFunc, LoadFunc, SQLiteRepository


class PluginFeatureStateRepository(SQLiteRepository):
    """`plugin_feature_state` 表 Repository。"""

    def __init__(
        self,
        conn: sqlite3.Connection,
        lock: Any,
        dumps: DumpFunc,
        loads: LoadFunc,
        request_plugin_reload: Callable[[str], None],
    ) -> None:
        super().__init__(conn, lock, dumps, loads)
        self._request_plugin_reload = request_plugin_reload

    def get_plugin_feature_state(self, plugin_name: str, feature_name: str) -> dict[str, Any]:
        row = self.conn.execute(
            """
            SELECT plugin_name, feature_name, enabled, reload_requested, last_status, last_error, updated_at
            FROM plugin_feature_state
            WHERE plugin_name=? AND feature_name=?
            """,
            (plugin_name, feature_name),
        ).fetchone()
        if row:
            return {
                "plugin_name": row["plugin_name"],
                "feature_name": row["feature_name"],
                "enabled": bool(row["enabled"]),
                "reload_requested": bool(row["reload_requested"]),
                "last_status": row["last_status"],
                "last_error": row["last_error"],
                "updated_at": row["updated_at"],
            }

        now = self.now()
        with self.lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO plugin_feature_state(plugin_name, feature_name, enabled, reload_requested, last_status, last_error, updated_at)
                VALUES(?, ?, 1, 0, 'unknown', '', ?)
                ON CONFLICT(plugin_name, feature_name) DO NOTHING
                """,
                (plugin_name, feature_name, now),
            )
        return {
            "plugin_name": plugin_name,
            "feature_name": feature_name,
            "enabled": True,
            "reload_requested": False,
            "last_status": "unknown",
            "last_error": "",
            "updated_at": now,
        }

    def set_plugin_feature_enabled(self, plugin_name: str, feature_name: str, enabled: bool) -> None:
        status = "enabled" if enabled else "disabled"
        with self.lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO plugin_feature_state(plugin_name, feature_name, enabled, reload_requested, last_status, last_error, updated_at)
                VALUES(?, ?, ?, 0, ?, '', ?)
                ON CONFLICT(plugin_name, feature_name) DO UPDATE SET
                    enabled=excluded.enabled,
                    last_status=excluded.last_status,
                    last_error='',
                    updated_at=excluded.updated_at
                """,
                (plugin_name, feature_name, 1 if enabled else 0, status, self.now()),
            )
        self._request_plugin_reload(plugin_name)

    def request_plugin_feature_reload(self, plugin_name: str, feature_name: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO plugin_feature_state(plugin_name, feature_name, enabled, reload_requested, last_status, last_error, updated_at)
                VALUES(?, ?, 1, 1, 'reload_requested', '', ?)
                ON CONFLICT(plugin_name, feature_name) DO UPDATE SET
                    reload_requested=1,
                    last_status='reload_requested',
                    updated_at=excluded.updated_at
                """,
                (plugin_name, feature_name, self.now()),
            )
        self._request_plugin_reload(plugin_name)

    def clear_plugin_feature_reload(self, plugin_name: str, feature_name: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "UPDATE plugin_feature_state SET reload_requested=0, updated_at=? WHERE plugin_name=? AND feature_name=?",
                (self.now(), plugin_name, feature_name),
            )

    def plugin_has_feature_reload(self, plugin_name: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM plugin_feature_state WHERE plugin_name=? AND reload_requested=1 LIMIT 1",
            (plugin_name,),
        ).fetchone()
        return row is not None

    def update_plugin_feature_status(
        self,
        plugin_name: str,
        feature_name: str,
        status: str,
        error: str = "",
    ) -> None:
        state = self.get_plugin_feature_state(plugin_name, feature_name)
        with self.lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO plugin_feature_state(plugin_name, feature_name, enabled, reload_requested, last_status, last_error, updated_at)
                VALUES(?, ?, ?, 0, ?, ?, ?)
                ON CONFLICT(plugin_name, feature_name) DO UPDATE SET
                    last_status=excluded.last_status,
                    last_error=excluded.last_error,
                    reload_requested=0,
                    updated_at=excluded.updated_at
                """,
                (plugin_name, feature_name, 1 if state["enabled"] else 0, status, error, self.now()),
            )
