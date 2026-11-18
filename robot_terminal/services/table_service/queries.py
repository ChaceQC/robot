from __future__ import annotations

import sqlite3
from typing import Any

from robot_terminal.services.table_service.plugin_state import TerminalPluginStateTableService
from robot_terminal.services.table_service.schema import TerminalTableSchemaGuard


class TerminalTableQueryService:
    """终端业务表查询服务。"""

    def __init__(
        self,
        *,
        conn: sqlite3.Connection,
        schema: TerminalTableSchemaGuard,
        plugin_tables: TerminalPluginStateTableService,
    ) -> None:
        self.conn = conn
        self.schema = schema
        self.plugin_tables = plugin_tables

    def list_rows(self, table: str, limit: int = 100) -> list[dict[str, Any]]:
        self.schema.ensure_business_table(table)
        if table == "ai_sessions":
            return self._list_ai_sessions(limit)
        if table == "scheduled_state":
            return self._list_scheduled_state(limit)
        if table == "plugin_state":
            return self.plugin_tables.list_plugin_state(limit)
        if table == "plugin_features":
            return self.plugin_tables.list_plugin_features(limit)
        return [dict(row) for row in self.conn.execute(f"SELECT * FROM {table} LIMIT ?", (limit,)).fetchall()]

    def _list_ai_sessions(self, limit: int) -> list[dict[str, Any]]:
        return [
            dict(row)
            for row in self.conn.execute(
                """
                SELECT user_id, cnt, sent, received, length(messages) AS bytes, updated_at
                FROM ai_sessions
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        ]

    def _list_scheduled_state(self, limit: int) -> list[dict[str, Any]]:
        return [
            dict(row)
            for row in self.conn.execute(
                """
                SELECT key, length(value) AS bytes, updated_at
                FROM scheduled_state
                ORDER BY key
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        ]
