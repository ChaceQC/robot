from __future__ import annotations

import sqlite3
from typing import Any

from robot_core.persistence.storage import SQLiteStorage
from robot_terminal.services.plugin_metadata import PluginMetadataScanner


class TerminalPluginStateTableService:
    """插件状态表和插件小功能状态表查询服务。"""

    def __init__(
        self,
        *,
        storage: SQLiteStorage,
        conn: sqlite3.Connection,
        metadata_scanner: PluginMetadataScanner,
    ) -> None:
        self.storage = storage
        self.conn = conn
        self.metadata_scanner = metadata_scanner

    def list_plugin_state(self, limit: int) -> list[dict[str, Any]]:
        self.ensure_plugin_state_for_files()
        plugin_metadata = self.metadata_scanner.current_plugin_metadata()
        plugin_names = list(plugin_metadata.keys())
        if not plugin_names:
            return []

        placeholders = ",".join("?" for _ in plugin_names)
        rows = [
            dict(row)
            for row in self.conn.execute(
                f"""
                SELECT name, enabled, reload_requested,
                       CASE WHEN last_status IN ('enabled', 'reload_requested') THEN 'unknown' ELSE last_status END AS last_status,
                       last_error, updated_at
                FROM plugin_state
                WHERE name IN ({placeholders})
                ORDER BY name
                LIMIT ?
                """,
                (*plugin_names, limit),
            ).fetchall()
        ]
        for row in rows:
            metadata = plugin_metadata.get(str(row.get("name")), {})
            row["display_name"] = metadata.get("display_name", "")
            row["description"] = metadata.get("description", "")
        return rows

    def list_plugin_features(self, limit: int) -> list[dict[str, Any]]:
        self.ensure_plugin_feature_state_for_files()
        feature_metadata = self.metadata_scanner.current_plugin_feature_metadata()
        if not feature_metadata:
            return []

        rows = [
            dict(row)
            for row in self.conn.execute(
                """
                SELECT plugin_name, feature_name, enabled, reload_requested,
                       CASE WHEN last_status IN ('enabled', 'reload_requested') THEN 'unknown' ELSE last_status END AS last_status,
                       last_error, updated_at
                FROM plugin_feature_state
                ORDER BY plugin_name, feature_name
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        ]
        current_keys = set(feature_metadata.keys())
        rows = [row for row in rows if (str(row["plugin_name"]), str(row["feature_name"])) in current_keys]
        for row in rows:
            metadata = feature_metadata.get((str(row["plugin_name"]), str(row["feature_name"])), {})
            row["display_name"] = metadata.get("display_name", "")
            row["description"] = metadata.get("description", "")
            row["trigger"] = metadata.get("trigger", "")
            row["permission"] = metadata.get("permission", "")
            row["cmd_type"] = metadata.get("cmd_type", "")
        return rows

    def ensure_plugin_state_for_files(self) -> None:
        for name in self.metadata_scanner.current_plugin_names():
            self.storage.get_plugin_state(name)

    def ensure_plugin_feature_state_for_files(self) -> None:
        for (plugin_name, feature_name), _metadata in self.metadata_scanner.current_plugin_feature_metadata().items():
            self.storage.get_plugin_feature_state(plugin_name, feature_name)
