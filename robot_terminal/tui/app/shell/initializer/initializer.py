from __future__ import annotations

from typing import Any

from robot_terminal.tui_core.app.initial_state import TuiInitialStateFactory


class RobotTuiInitializer:
    """RobotTui runtime 初始状态初始化器。"""

    @staticmethod
    def initialize(app: object, *, table: str, mode: str, log_channel: str) -> None:
        app.initial_states = TuiInitialStateFactory()
        initial_state = app.initial_states.normalize(table=table, mode=mode, log_channel=log_channel)
        app.mode = initial_state.mode
        app.table_name = initial_state.table_name
        app.log_channel = initial_state.log_channel
        app.rows: list[dict[str, Any]] = []
