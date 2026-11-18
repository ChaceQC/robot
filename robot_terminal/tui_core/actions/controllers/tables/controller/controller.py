from __future__ import annotations

from typing import Any

from robot_terminal.services.database import DbManager
from robot_terminal.tui_core.actions.controllers.tables.registry import TableActionRegistry


class TableActionController:
    """业务表 TUI 动作控制器门面。"""

    def __init__(self, db: DbManager, *, registry: TableActionRegistry | None = None) -> None:
        self.db = db
        self.registry = registry or TableActionRegistry(db)
        self.plugin_state = self.registry.plugin_state
        self.plugin_features = self.registry.plugin_features
        self.table_rows = self.registry.table_rows

    def toggle(self, table_name: str, row: dict[str, Any] | None) -> bool:
        if not row:
            return False
        strategy = self.registry.plugin_strategy(table_name)
        return False if strategy is None else strategy.toggle(row)

    def reload(self, table_name: str, row: dict[str, Any] | None) -> bool:
        if not row:
            return False
        strategy = self.registry.plugin_strategy(table_name)
        return False if strategy is None else strategy.reload(row)

    def clear_context(self, table_name: str, row: dict[str, Any] | None) -> bool:
        if not row:
            return False
        strategy = self.registry.plugin_strategy(table_name)
        return False if strategy is None else strategy.clear_reload(row)

    def delete_row(self, table_name: str, row: dict[str, Any] | None) -> bool:
        if not row:
            return False
        return self.registry.table_rows.delete(table_name, row)

    def add_row(self, table_name: str, values: dict[str, str]) -> bool:
        return self.db.insert_row(table_name, values)

    def edit_row(self, table_name: str, row: dict[str, Any] | None, values: dict[str, str]) -> bool:
        if not row:
            return False
        return self.db.update_row(table_name, row, values)
