from __future__ import annotations

from typing import Any

from textual.widgets import DataTable

from robot_terminal.presenters.logs import LogPresenter
from robot_terminal.presenters.logs.constants import LOG_COLUMN_WIDTHS
from robot_terminal.tui_core.tables.renderer.logs.configurator import LogTableConfigurator


class LogTableRenderer:
    """日志 DataTable 渲染策略。"""

    def __init__(
        self,
        log_presenter: LogPresenter,
        *,
        configurator: LogTableConfigurator | None = None,
    ) -> None:
        self.log_presenter = log_presenter
        self.configurator = configurator or LogTableConfigurator()

    @staticmethod
    def configure(data: DataTable) -> None:
        LogTableConfigurator.configure(data)

    def rebuild(self, data: DataTable, rows: list[dict[str, Any]]) -> None:
        self.configurator.configure(data)
        data.clear(columns=True)
        for column in self.log_presenter.columns:
            data.add_column(column, key=column, width=LOG_COLUMN_WIDTHS.get(column))
        self.append_rows(data, rows)

    def append_rows(self, data: DataTable, rows: list[dict[str, Any]]) -> None:
        for row in rows:
            self.add_row(data, row)

    def add_row(self, data: DataTable, row: dict[str, Any]) -> None:
        data.add_row(*self.log_presenter.row_cells(row), key=str(row["event_id"]))
