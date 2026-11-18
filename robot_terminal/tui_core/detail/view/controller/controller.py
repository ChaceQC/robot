from __future__ import annotations

from typing import Any

from robot_terminal.presenters.logs import LogPresenter
from robot_terminal.presenters.tables import TablePresenter
from robot_terminal.tui_core.detail.view.protocols import DetailWidget


class TuiDetailViewController:
    """TUI 右侧详情视图控制器。"""

    def __init__(self, *, log_presenter: LogPresenter, table_presenter: TablePresenter) -> None:
        self.log_presenter = log_presenter
        self.table_presenter = table_presenter

    def render(
        self,
        *,
        title_widget: DetailWidget,
        detail_widget: DetailWidget,
        mode: str,
        log_channel: str,
        table_name: str,
        row: dict[str, Any] | None,
        selected_event_id: int | None,
    ) -> None:
        if mode == "logs":
            title, text = self.log_presenter.detail(log_channel, row, selected_event_id)
        else:
            title, text = self.table_presenter.detail(table_name, row)
        title_widget.update(title)
        detail_widget.update(text)
