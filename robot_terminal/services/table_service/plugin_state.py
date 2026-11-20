from __future__ import annotations

from typing import Any

from robot_core.application.plugin_admin import PluginAdmin
from robot_terminal.services.plugin_metadata import PluginMetadataScanner


class TerminalPluginStateTableService:
    """插件状态表和插件小功能状态表查询服务。"""

    def __init__(
        self,
        *,
        plugin_admin: PluginAdmin,
        metadata_scanner: PluginMetadataScanner,
    ) -> None:
        self.plugin_admin = plugin_admin
        self.metadata_scanner = metadata_scanner

    def list_plugin_state(self, limit: int) -> list[dict[str, Any]]:
        plugin_metadata = self.metadata_scanner.current_plugin_metadata()
        rows = self.plugin_admin.list_plugins(plugin_metadata)
        if limit >= 0:
            rows = rows[:limit]
        for row in rows:
            row.update(plugin_metadata[row["name"]])
        return rows

    def list_plugin_features(self, limit: int) -> list[dict[str, Any]]:
        feature_metadata = self.metadata_scanner.current_plugin_feature_metadata()
        rows = self.plugin_admin.list_features(feature_metadata)
        if limit >= 0:
            rows = rows[:limit]
        for row in rows:
            metadata = feature_metadata[row["plugin_name"], row["feature_name"]]
            for field in ("display_name", "description", "trigger", "permission", "cmd_type"):
                row[field] = metadata[field]
        return rows
