from __future__ import annotations

from typing import Any

from textual.widgets import DataTable

from robot_terminal.presenters.logs import LogPresenter
from robot_terminal.presenters.tables import TablePresenter
from robot_terminal.tui_core.tables.renderer.business import BusinessTableRenderer
from robot_terminal.tui_core.tables.renderer.logs import LogTableRenderer


class DataTableRenderer:
    """Textual DataTable 渲染器门面。"""

    def __init__(self, log_presenter: LogPresenter, table_presenter: TablePresenter) -> None:
        self.log_presenter = log_presenter
        self.table_presenter = table_presenter
        self.business_renderer = BusinessTableRenderer(table_presenter)
        self.log_renderer = LogTableRenderer(log_presenter)

    @staticmethod
    def configure_business_table(data: DataTable) -> None:
        BusinessTableRenderer.configure(data)

    def render_business_table(self, data: DataTable, table_name: str, rows: list[dict[str, Any]]) -> list[str]:
        return self.business_renderer.render(data, table_name, rows)

    @staticmethod
    def configure_log_table(data: DataTable) -> None:
        LogTableRenderer.configure(data)

    def rebuild_log_table(self, data: DataTable, rows: list[dict[str, Any]]) -> None:
        self.log_renderer.rebuild(data, rows)

    def append_log_rows(self, data: DataTable, rows: list[dict[str, Any]]) -> None:
        self.log_renderer.append_rows(data, rows)

    def add_log_row(self, data: DataTable, row: dict[str, Any]) -> None:
        self.log_renderer.add_row(data, row)
