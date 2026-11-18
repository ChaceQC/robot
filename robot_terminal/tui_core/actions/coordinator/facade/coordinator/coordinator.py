from __future__ import annotations

from robot_terminal.tui_core.actions.context import TuiActionContext
from robot_terminal.tui_core.actions.controllers import LogActionController, TableActionController
from robot_terminal.tui_core.actions.coordinator.facade.log_dispatcher import LogActionDispatcher
from robot_terminal.tui_core.actions.coordinator.facade.table_dispatcher import TableActionDispatcher
from robot_terminal.tui_core.actions.coordinator.results import TuiActionResult


class TuiActionCoordinator:
    """TUI 动作协调器门面。"""

    def __init__(
        self,
        *,
        table_actions: TableActionController,
        log_actions: LogActionController,
    ) -> None:
        self.table_actions = table_actions
        self.log_actions = log_actions
        self.table_dispatcher = TableActionDispatcher(table_actions)
        self.log_dispatcher = LogActionDispatcher(log_actions)

    def toggle_plugin(self, context: TuiActionContext) -> TuiActionResult:
        return self.table_dispatcher.toggle_plugin(context)

    def reload_plugin(self, context: TuiActionContext) -> TuiActionResult:
        return self.table_dispatcher.reload_plugin(context)

    def context_clear(self, context: TuiActionContext) -> TuiActionResult:
        if context.mode == "logs":
            return self.log_dispatcher.clear(context)
        return self.table_dispatcher.clear_context(context)

    def delete_row(self, context: TuiActionContext) -> TuiActionResult:
        return self.table_dispatcher.delete_row(context)

    def add_row(self, context: TuiActionContext, values: dict[str, str]) -> TuiActionResult:
        return self.table_dispatcher.add_row(context, values)

    def edit_row(self, context: TuiActionContext, values: dict[str, str]) -> TuiActionResult:
        return self.table_dispatcher.edit_row(context, values)
