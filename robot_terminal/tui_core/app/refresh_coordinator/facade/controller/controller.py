from __future__ import annotations

from collections.abc import Callable
from typing import Any

from robot_terminal.presenters.logs import LogPresenter
from robot_terminal.presenters.tables import TablePresenter
from robot_terminal.tui_core.app.refresh_coordinator.chrome import RefreshChromeController
from robot_terminal.tui_core.app.refresh_coordinator.dispatch import RefreshDispatchController
from robot_terminal.tui_core.app.refresh_coordinator.log_flow import LogRefreshFlow
from robot_terminal.tui_core.app.refresh_coordinator.protocols import RefreshTextWidget
from robot_terminal.tui_core.app.refresh_coordinator.table_flow import TableRefreshFlow
from robot_terminal.tui_core.logs.view import TuiLogViewController
from robot_terminal.tui_core.tables.view import TuiTableViewController


class TuiRefreshCoordinator:
    """TUI 刷新协调器门面。"""

    def __init__(
        self,
        *,
        table_presenter: TablePresenter,
        log_presenter: LogPresenter,
        table_view: TuiTableViewController,
        log_view: TuiLogViewController,
        rows_updater: Callable[[list[dict[str, Any]]], None],
        detail_updater: Callable[[int | None], None],
    ) -> None:
        self.table_presenter = table_presenter
        self.log_presenter = log_presenter
        self.table_view = table_view
        self.log_view = log_view
        self.rows_updater = rows_updater
        self.detail_updater = detail_updater
        self.chrome = RefreshChromeController(
            table_presenter=table_presenter,
            log_presenter=log_presenter,
        )
        self.dispatcher = RefreshDispatchController()
        self.table_flow = TableRefreshFlow(
            table_view=table_view,
            rows_updater=rows_updater,
            detail_updater=detail_updater,
            chrome=self.chrome,
        )
        self.log_flow = LogRefreshFlow(
            log_view=log_view,
            rows_updater=rows_updater,
            chrome=self.chrome,
        )

    def refresh_current(
        self,
        *,
        mode: str,
        refresh_table: Any,
        refresh_logs: Any,
    ) -> None:
        self.dispatcher.refresh_current(
            mode=mode,
            refresh_table=refresh_table,
            refresh_logs=refresh_logs,
        )

    def refresh_table(
        self,
        *,
        title_widget: RefreshTextWidget,
        status_widget: RefreshTextWidget,
        data: Any,
        table_name: str,
        limit: int,
    ) -> list[dict[str, Any]]:
        return self.table_flow.refresh(
            title_widget=title_widget,
            status_widget=status_widget,
            data=data,
            table_name=table_name,
            limit=limit,
        )

    def refresh_logs(
        self,
        *,
        title_widget: RefreshTextWidget,
        status_widget: RefreshTextWidget,
        data: Any,
        log_channel: str,
        current_rows: list[dict[str, Any]],
        log_limit: int,
    ) -> list[dict[str, Any]]:
        return self.log_flow.refresh(
            title_widget=title_widget,
            status_widget=status_widget,
            data=data,
            log_channel=log_channel,
            current_rows=current_rows,
            log_limit=log_limit,
        )

    def update_status(self, *, status_widget: RefreshTextWidget, mode: str) -> None:
        self.chrome.update_status(status_widget=status_widget, mode=mode)

    def apply_action_result(
        self,
        result: Any,
        *,
        refresh_table: Any,
        refresh_logs: Any,
    ) -> None:
        self.dispatcher.apply_action_result(
            result,
            refresh_table=refresh_table,
            refresh_logs=refresh_logs,
        )
