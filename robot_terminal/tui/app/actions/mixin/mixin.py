from __future__ import annotations

from typing import Any

from robot_terminal.presenters.tables.constants import PLUGIN_TABLES
from robot_terminal.services.table_service.crud import CRUD_TABLES
from robot_terminal.tui.app.actions.invoker import RuntimeActionInvoker
from robot_terminal.tui.app.actions.result_applier import RuntimeActionResultApplier


class RobotTuiActionMixin:
    """插件和业务表动作入口。"""

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action in {"add_row", "edit_row", "delete_row"}:
            return self.mode == "table" and self.table_name in CRUD_TABLES
        if action == "context_clear" and self.mode == "logs":
            return True
        if action in {"toggle_plugin", "reload_plugin", "context_clear"}:
            return self.mode == "table" and self.table_name in PLUGIN_TABLES
        return super().check_action(action, parameters)

    def apply_action_result(self, result: Any) -> None:
        RuntimeActionResultApplier.apply(self, result)

    def action_toggle_plugin(self) -> None:
        RuntimeActionInvoker.toggle_plugin(self)

    def action_reload_plugin(self) -> None:
        RuntimeActionInvoker.reload_plugin(self)

    def action_context_clear(self) -> None:
        RuntimeActionInvoker.context_clear(self)

    def action_delete_row(self) -> None:
        RuntimeActionInvoker.delete_row(self)

    def action_add_row(self) -> None:
        RuntimeActionInvoker.add_row(self)

    def action_edit_row(self) -> None:
        RuntimeActionInvoker.edit_row(self)
