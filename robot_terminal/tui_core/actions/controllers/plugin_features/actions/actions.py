from __future__ import annotations

from typing import Any

from robot_terminal.services.database import DbManager


class PluginFeatureActions:
    """插件小功能状态动作策略。"""

    table_name = "plugin_features"

    def __init__(self, db: DbManager) -> None:
        self.db = db

    def toggle(self, row: dict[str, Any]) -> bool:
        self.db.plugin_feature_enable(
            str(row["plugin_name"]),
            str(row["feature_name"]),
            not bool(row["enabled"]),
        )
        return True

    def reload(self, row: dict[str, Any]) -> bool:
        self.db.plugin_feature_reload(str(row["plugin_name"]), str(row["feature_name"]))
        return True

    def clear_reload(self, row: dict[str, Any]) -> bool:
        self.db.plugin_feature_clear_reload(str(row["plugin_name"]), str(row["feature_name"]))
        return True
