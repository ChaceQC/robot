from __future__ import annotations

from robot_terminal.tui.app.navigation.actions import RuntimeNavigationActionInvoker
from robot_terminal.tui.app.navigation.result_applier import RuntimeNavigationResultApplier
from robot_terminal.tui_core.navigation.actions import TuiNavigationActionResult


class RobotTuiNavigationMixin:
    """页面导航 action 入口。"""

    def apply_navigation_action_result(self, result: TuiNavigationActionResult) -> None:
        RuntimeNavigationResultApplier.apply(self, result)

    def action_next_view(self) -> None:
        RuntimeNavigationActionInvoker.next_view(self)

    def action_plugins(self) -> None:
        RuntimeNavigationActionInvoker.plugins(self)

    def action_plugin_features(self) -> None:
        RuntimeNavigationActionInvoker.plugin_features(self)

    def action_logs_message(self) -> None:
        RuntimeNavigationActionInvoker.logs_message(self)

    def action_logs_command(self) -> None:
        RuntimeNavigationActionInvoker.logs_command(self)

    def action_logs_all(self) -> None:
        RuntimeNavigationActionInvoker.logs_all(self)
