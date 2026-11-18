from __future__ import annotations

from robot_terminal.presenters.logs import LogPresenter
from robot_terminal.presenters.tables import TablePresenter
from robot_terminal.tui_core.app.refresh_coordinator.protocols import RefreshTextWidget


class RefreshStatusController:
    """TUI 刷新状态栏控制器。"""

    def __init__(self, *, table_presenter: TablePresenter, log_presenter: LogPresenter) -> None:
        self.table_presenter = table_presenter
        self.log_presenter = log_presenter

    def update_status(self, *, status_widget: RefreshTextWidget, mode: str) -> None:
        if mode == "logs":
            status_widget.update(self.log_presenter.status_text())
        else:
            status_widget.update(self.table_presenter.status_text())
