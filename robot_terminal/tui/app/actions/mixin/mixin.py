from __future__ import annotations

from typing import Any

from robot_terminal.tui.app.actions.invoker import RuntimeActionInvoker
from robot_terminal.tui.app.actions.result_applier import RuntimeActionResultApplier


class RobotTuiActionMixin:
    """插件和业务表动作入口。"""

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
