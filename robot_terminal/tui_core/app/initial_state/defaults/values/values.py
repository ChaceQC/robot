from __future__ import annotations

from dataclasses import dataclass

from robot_terminal.services.shared import BUSINESS_TABLES, LOG_CHANNELS


@dataclass(frozen=True, slots=True)
class TuiInitialStateDefaults:
    """TUI 初始状态默认值。"""

    business_tables: list[str]
    log_channels: list[str]
    default_table: str
    default_log_channel: str

    @classmethod
    def create(
        cls,
        *,
        business_tables: list[str] | None = None,
        log_channels: list[str] | None = None,
        default_table: str = "plugin_state",
        default_log_channel: str = "message",
    ) -> "TuiInitialStateDefaults":
        return cls(
            business_tables=business_tables or BUSINESS_TABLES,
            log_channels=log_channels or LOG_CHANNELS,
            default_table=default_table,
            default_log_channel=default_log_channel,
        )
