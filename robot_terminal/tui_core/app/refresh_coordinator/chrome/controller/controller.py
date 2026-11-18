from __future__ import annotations

from robot_terminal.presenters.logs import LogPresenter
from robot_terminal.presenters.tables import TablePresenter
from robot_terminal.tui_core.app.refresh_coordinator.chrome.status import RefreshStatusController
from robot_terminal.tui_core.app.refresh_coordinator.chrome.title import RefreshTitleController
from robot_terminal.tui_core.app.refresh_coordinator.protocols import RefreshTextWidget


class RefreshChromeController:
    """TUI 刷新过程中的标题和状态栏控制器。"""

    def __init__(
        self,
        *,
        table_presenter: TablePresenter,
        log_presenter: LogPresenter,
        title_controller: RefreshTitleController | None = None,
        status_controller: RefreshStatusController | None = None,
    ) -> None:
        self.table_presenter = table_presenter
        self.log_presenter = log_presenter
        self.title_controller = title_controller or RefreshTitleController()
        self.status_controller = status_controller or RefreshStatusController(
            table_presenter=table_presenter,
            log_presenter=log_presenter,
        )

    @staticmethod
    def update_table_title(*, title_widget: RefreshTextWidget, table_name: str) -> None:
        RefreshTitleController.update_table_title(title_widget=title_widget, table_name=table_name)

    @staticmethod
    def update_log_title(*, title_widget: RefreshTextWidget, log_channel: str) -> None:
        RefreshTitleController.update_log_title(title_widget=title_widget, log_channel=log_channel)

    def update_status(self, *, status_widget: RefreshTextWidget, mode: str) -> None:
        self.status_controller.update_status(status_widget=status_widget, mode=mode)
