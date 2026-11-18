from __future__ import annotations

from typing import Any

from rich.text import Text

from robot_terminal.presenters.tables.cells import TableCellPresenter
from robot_terminal.presenters.tables.columns import TableColumnPresenter
from robot_terminal.presenters.tables.constants import TABLE_ORDER
from robot_terminal.presenters.tables.detail import TableDetailPresenter
from robot_terminal.presenters.tables.status import TableStatusPresenter


class TablePresenter:
    """SQLite 业务表 TUI 展示模型门面。"""

    table_order = TABLE_ORDER

    @staticmethod
    def columns_for(table_name: str, rows: list[dict[str, Any]]) -> list[str]:
        return TableColumnPresenter.columns_for(table_name, rows)

    def row_cells(self, table_name: str, row: dict[str, Any], columns: list[str]) -> list[Text]:
        return TableCellPresenter.row_cells(table_name, row, columns)

    @staticmethod
    def detail(table_name: str, row: dict[str, Any] | None) -> tuple[str, Text]:
        return TableDetailPresenter.detail(table_name, row)

    @staticmethod
    def status_text() -> str:
        return TableStatusPresenter.text()
