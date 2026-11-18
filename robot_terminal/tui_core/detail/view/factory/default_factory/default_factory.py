from __future__ import annotations

from robot_terminal.presenters.logs import LogPresenter
from robot_terminal.presenters.tables import TablePresenter
from robot_terminal.tui_core.detail.view.controller import TuiDetailViewController


def create_default_detail_view_controller(
    *,
    log_presenter: LogPresenter,
    table_presenter: TablePresenter,
) -> TuiDetailViewController:
    return TuiDetailViewController(log_presenter=log_presenter, table_presenter=table_presenter)
