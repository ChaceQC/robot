from __future__ import annotations

from collections.abc import Callable
from typing import Any

from robot_terminal.tui_core.app.refresh_coordinator.chrome import RefreshChromeController
from robot_terminal.tui_core.app.refresh_coordinator.log_flow.updates import LogRefreshStateUpdater
from robot_terminal.tui_core.app.refresh_coordinator.protocols import RefreshTextWidget
from robot_terminal.tui_core.logs.view import TuiLogViewController


class LogRefreshFlow:
    """日志刷新流程。"""

    def __init__(
        self,
        *,
        log_view: TuiLogViewController,
        rows_updater: Callable[[list[dict[str, Any]]], None],
        chrome: RefreshChromeController,
        state_updater: LogRefreshStateUpdater | None = None,
    ) -> None:
        self.log_view = log_view
        self.rows_updater = rows_updater
        self.chrome = chrome
        self.state_updater = state_updater or LogRefreshStateUpdater(rows_updater=rows_updater)

    def refresh(
        self,
        *,
        title_widget: RefreshTextWidget,
        status_widget: RefreshTextWidget,
        data: Any,
        log_channel: str,
        current_rows: list[dict[str, Any]],
        log_limit: int,
    ) -> list[dict[str, Any]]:
        self.chrome.update_log_title(title_widget=title_widget, log_channel=log_channel)
        rows = self.log_view.refresh(
            data=data,
            log_channel=log_channel,
            current_rows=current_rows,
            log_limit=log_limit,
        )
        self.state_updater.apply(rows)
        self.chrome.update_status(status_widget=status_widget, mode="logs")
        return rows
