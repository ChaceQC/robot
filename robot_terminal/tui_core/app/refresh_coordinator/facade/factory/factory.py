from __future__ import annotations

from collections.abc import Callable

from robot_terminal.presenters.logs import LogPresenter
from robot_terminal.presenters.tables import TablePresenter
from robot_terminal.tui_core.app.refresh_coordinator.facade.controller import TuiRefreshCoordinator
from robot_terminal.tui_core.logs.view import TuiLogViewController
from robot_terminal.tui_core.tables.view import TuiTableViewController


def create_default_refresh_coordinator(
    *,
    table_presenter: TablePresenter,
    log_presenter: LogPresenter,
    table_view: TuiTableViewController,
    log_view: TuiLogViewController,
    rows_updater: Callable[[list[dict]], None],
    detail_updater: Callable[[int | None], None],
) -> TuiRefreshCoordinator:
    return TuiRefreshCoordinator(
        table_presenter=table_presenter,
        log_presenter=log_presenter,
        table_view=table_view,
        log_view=log_view,
        rows_updater=rows_updater,
        detail_updater=detail_updater,
    )
