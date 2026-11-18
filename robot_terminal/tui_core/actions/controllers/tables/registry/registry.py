from __future__ import annotations

from typing import Protocol

from robot_terminal.services.database import DbManager
from robot_terminal.tui_core.actions.controllers.plugin_features import PluginFeatureActions
from robot_terminal.tui_core.actions.controllers.plugin_state import PluginStateActions
from robot_terminal.tui_core.actions.controllers.table_rows import BusinessTableRowActions


class PluginTableActions(Protocol):
    table_name: str

    def toggle(self, row: dict) -> bool:
        pass

    def reload(self, row: dict) -> bool:
        pass

    def clear_reload(self, row: dict) -> bool:
        pass


class TableActionRegistry:
    """业务表动作策略注册表。"""

    def __init__(self, db: DbManager) -> None:
        self.db = db
        self.plugin_state = PluginStateActions(db)
        self.plugin_features = PluginFeatureActions(db)
        self.table_rows = BusinessTableRowActions(db)
        self.plugin_strategies: dict[str, PluginTableActions] = {
            self.plugin_state.table_name: self.plugin_state,
            self.plugin_features.table_name: self.plugin_features,
        }

    def plugin_strategy(self, table_name: str) -> PluginTableActions | None:
        return self.plugin_strategies.get(table_name)
