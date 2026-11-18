from __future__ import annotations

from collections.abc import Callable
from typing import Any

from robot_terminal.tui_core.app.refresh_coordinator.chrome import RefreshChromeController
from robot_terminal.tui_core.app.refresh_coordinator.protocols import RefreshTextWidget
from robot_terminal.tui_core.app.refresh_coordinator.table_flow.updates import TableRefreshStateUpdater
from robot_terminal.tui_core.tables.view import TuiTableViewController


class TableRefreshFlow:
    """业务表刷新流程。"""

    def __init__(
        self,
        *,
        table_view: TuiTableViewController,
        rows_updater: Callable[[list[dict[str, Any]]], None],
        detail_updater: Callable[[int | None], None],
        chrome: RefreshChromeController,
        state_updater: TableRefreshStateUpdater | None = None,
    ) -> None:
        self.table_view = table_view
        self.rows_updater = rows_updater
        self.detail_updater = detail_updater
        self.chrome = chrome
        self.state_updater = state_updater or TableRefreshStateUpdater(
            rows_updater=rows_updater,
            detail_updater=detail_updater,
        )

    def refresh(
        self,
        *,
        title_widget: RefreshTextWidget,
        status_widget: RefreshTextWidget,
        data: Any,
        table_name: str,
        limit: int,
    ) -> list[dict[str, Any]]:
        self.chrome.update_table_title(title_widget=title_widget, table_name=table_name)
        rows = self.table_view.refresh(data=data, table_name=table_name, limit=limit)
        self.state_updater.apply(rows, selected_index=getattr(data, "cursor_row", None))
        self.chrome.update_status(status_widget=status_widget, mode="table")
        return rows
