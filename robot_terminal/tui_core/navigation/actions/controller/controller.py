from __future__ import annotations

from robot_terminal.tui_core.navigation.actions.results import TuiNavigationActionResult
from robot_terminal.tui_core.navigation.state import TuiNavigationController, TuiNavigationState


class TuiNavigationActionController:
    """TUI 页面导航 action 控制器。"""

    def __init__(self, navigation: TuiNavigationController) -> None:
        self.navigation = navigation

    def next_view(self, state: TuiNavigationState) -> TuiNavigationActionResult:
        return TuiNavigationActionResult(
            state=self.navigation.next_view(state),
            refresh="current",
        )

    def plugins(self, state: TuiNavigationState) -> TuiNavigationActionResult:
        return TuiNavigationActionResult(
            state=self.navigation.table(state, "plugin_state"),
            refresh="table",
        )

    def plugin_features(self, state: TuiNavigationState) -> TuiNavigationActionResult:
        return TuiNavigationActionResult(
            state=self.navigation.table(state, "plugin_features"),
            refresh="table",
        )

    def logs_message(self, state: TuiNavigationState) -> TuiNavigationActionResult:
        return self.log_channel(state, "message")

    def logs_command(self, state: TuiNavigationState) -> TuiNavigationActionResult:
        return self.log_channel(state, "command")

    def logs_all(self, state: TuiNavigationState) -> TuiNavigationActionResult:
        return self.log_channel(state, "all")

    def log_channel(self, state: TuiNavigationState, log_channel: str) -> TuiNavigationActionResult:
        return TuiNavigationActionResult(
            state=self.navigation.log_channel(state, log_channel),
            refresh="logs",
        )
