from __future__ import annotations

from robot_terminal.tui_core.app.initial_state.defaults import TuiInitialStateDefaults
from robot_terminal.tui_core.app.initial_state.models import TuiInitialState


class TuiInitialStateNormalizer:
    """TUI 初始状态归一化策略。"""

    def __init__(self, *, defaults: TuiInitialStateDefaults) -> None:
        self.defaults = defaults

    def normalize(
        self,
        table: str = "plugin_state",
        *,
        mode: str = "table",
        log_channel: str = "message",
    ) -> TuiInitialState:
        if table in self.defaults.log_channels:
            mode = "logs"
            log_channel = table
            table = self.defaults.default_table
        normalized_mode = "logs" if mode == "logs" else "table"
        normalized_table = table if table in self.defaults.business_tables else self.defaults.default_table
        normalized_log_channel = (
            log_channel if log_channel in self.defaults.log_channels else self.defaults.default_log_channel
        )
        return TuiInitialState(
            mode=normalized_mode,
            table_name=normalized_table,
            log_channel=normalized_log_channel,
        )
