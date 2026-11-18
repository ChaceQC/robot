from __future__ import annotations

from typing import Any

from robot_terminal.services.database import DbManager


class PluginStateActions:
    """插件状态动作策略。"""

    table_name = "plugin_state"

    def __init__(self, db: DbManager) -> None:
        self.db = db

    def toggle(self, row: dict[str, Any]) -> bool:
        self.db.plugin_enable(str(row["name"]), not bool(row["enabled"]))
        return True

    def reload(self, row: dict[str, Any]) -> bool:
        self.db.plugin_reload(str(row["name"]))
        return True

    def clear_reload(self, row: dict[str, Any]) -> bool:
        self.db.plugin_clear_reload(str(row["name"]))
        return True
