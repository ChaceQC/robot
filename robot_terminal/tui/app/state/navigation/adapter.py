from __future__ import annotations

from robot_terminal.tui_core.navigation.state import TuiNavigationState


class RuntimeNavigationStateAdapter:
    """RobotTui runtime navigation state 适配器。"""

    @staticmethod
    def navigation_state(app: object) -> TuiNavigationState:
        return TuiNavigationState(mode=app.mode, table_name=app.table_name, log_channel=app.log_channel)

    @staticmethod
    def apply_navigation_state(app: object, state: TuiNavigationState) -> None:
        app.mode = state.mode
        app.table_name = state.table_name
        app.log_channel = state.log_channel
