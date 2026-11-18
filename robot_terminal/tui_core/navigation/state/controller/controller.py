from __future__ import annotations

from robot_terminal.tui_core.navigation.state.cycle import NavigationCycle
from robot_terminal.tui_core.navigation.state.models import TuiNavigationState


class TuiNavigationController:
    """TUI 视图导航状态控制器。"""

    def __init__(self, *, table_order: list[str], log_order: list[str]) -> None:
        self.table_order = table_order
        self.log_order = log_order
        self.cycle = NavigationCycle()

    def next_view(self, state: TuiNavigationState) -> TuiNavigationState:
        if state.mode == "logs":
            return self.log_channel(state, self.cycle.next_item(self.log_order, state.log_channel))
        return self.table(state, self.cycle.next_item(self.table_order, state.table_name))

    @staticmethod
    def table(state: TuiNavigationState, table_name: str) -> TuiNavigationState:
        return TuiNavigationState(mode="table", table_name=table_name, log_channel=state.log_channel)

    @staticmethod
    def log_channel(state: TuiNavigationState, log_channel: str) -> TuiNavigationState:
        return TuiNavigationState(mode="logs", table_name=state.table_name, log_channel=log_channel)

    def _next_item(self, items: list[str], current: str) -> str:
        return self.cycle.next_item(items, current)
