from __future__ import annotations

from robot_terminal.tui_core.app.initial_state.defaults import TuiInitialStateDefaults
from robot_terminal.tui_core.app.initial_state.models import TuiInitialState
from robot_terminal.tui_core.app.initial_state.normalizer import TuiInitialStateNormalizer


class TuiInitialStateFactory:
    """TUI 初始状态归一化工厂。"""

    def __init__(
        self,
        *,
        business_tables: list[str] | None = None,
        log_channels: list[str] | None = None,
        default_table: str = "plugin_state",
        default_log_channel: str = "message",
    ) -> None:
        self.defaults = TuiInitialStateDefaults.create(
            business_tables=business_tables,
            log_channels=log_channels,
            default_table=default_table,
            default_log_channel=default_log_channel,
        )
        self.business_tables = self.defaults.business_tables
        self.log_channels = self.defaults.log_channels
        self.default_table = self.defaults.default_table
        self.default_log_channel = self.defaults.default_log_channel
        self.normalizer = TuiInitialStateNormalizer(defaults=self.defaults)

    def normalize(
        self,
        table: str = "plugin_state",
        *,
        mode: str = "table",
        log_channel: str = "message",
    ) -> TuiInitialState:
        return self.normalizer.normalize(table=table, mode=mode, log_channel=log_channel)
