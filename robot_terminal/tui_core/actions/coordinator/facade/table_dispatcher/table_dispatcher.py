from __future__ import annotations

from robot_terminal.tui_core.actions.context import TuiActionContext
from robot_terminal.tui_core.actions.controllers import TableActionController
from robot_terminal.tui_core.actions.coordinator.results import TuiActionResult


class TableActionDispatcher:
    """表格动作分发器。"""

    def __init__(self, table_actions: TableActionController) -> None:
        self.table_actions = table_actions

    def toggle_plugin(self, context: TuiActionContext) -> TuiActionResult:
        if context.mode != "table":
            return TuiActionResult.none()
        if self.table_actions.toggle(context.table_name, context.row):
            return TuiActionResult.table()
        return TuiActionResult.none()

    def reload_plugin(self, context: TuiActionContext) -> TuiActionResult:
        if context.mode != "table":
            return TuiActionResult.none()
        if self.table_actions.reload(context.table_name, context.row):
            return TuiActionResult.table()
        return TuiActionResult.none()

    def clear_context(self, context: TuiActionContext) -> TuiActionResult:
        if context.mode != "table":
            return TuiActionResult.none()
        if self.table_actions.clear_context(context.table_name, context.row):
            return TuiActionResult.table()
        return TuiActionResult.none()

    def delete_row(self, context: TuiActionContext) -> TuiActionResult:
        if context.mode != "table":
            return TuiActionResult.none()
        if self.table_actions.delete_row(context.table_name, context.row):
            return TuiActionResult.table()
        return TuiActionResult.none()

    def add_row(self, context: TuiActionContext, values: dict[str, str]) -> TuiActionResult:
        if context.mode != "table":
            return TuiActionResult.none()
        if self.table_actions.add_row(context.table_name, values):
            return TuiActionResult.table()
        return TuiActionResult.none()

    def edit_row(self, context: TuiActionContext, values: dict[str, str]) -> TuiActionResult:
        if context.mode != "table":
            return TuiActionResult.none()
        if self.table_actions.edit_row(context.table_name, context.row, values):
            return TuiActionResult.table()
        return TuiActionResult.none()
