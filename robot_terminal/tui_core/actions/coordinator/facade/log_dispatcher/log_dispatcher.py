from __future__ import annotations

from robot_terminal.tui_core.actions.context import TuiActionContext
from robot_terminal.tui_core.actions.controllers import LogActionController
from robot_terminal.tui_core.actions.coordinator.results import TuiActionResult


class LogActionDispatcher:
    """日志动作分发器。"""

    def __init__(self, log_actions: LogActionController) -> None:
        self.log_actions = log_actions

    def clear(self, context: TuiActionContext) -> TuiActionResult:
        if context.mode != "logs":
            return TuiActionResult.none()
        self.log_actions.clear(context.log_channel)
        return TuiActionResult.logs()
