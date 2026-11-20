from __future__ import annotations

from typing import Any

from textual.widgets import DataTable

from robot_terminal.presenters.tables import TablePresenter
from robot_terminal.presenters.tables.constants import PLUGIN_STATUS_LABELS, PLUGIN_TABLES
from robot_terminal.tui_core.tables.renderer.business.configurator import BusinessTableConfigurator


class BusinessTableRenderer:
    """SQLite 业务表 DataTable 渲染策略。"""

    _TABLE_NAME_ATTRIBUTE = "_robot_table_name"

    def __init__(
        self,
        table_presenter: TablePresenter,
        *,
        configurator: BusinessTableConfigurator | None = None,
    ) -> None:
        self.table_presenter = table_presenter
        self.configurator = configurator or BusinessTableConfigurator()

    @staticmethod
    def configure(data: DataTable) -> None:
        BusinessTableConfigurator.configure(data)

    def render(self, data: DataTable, table_name: str, rows: list[dict[str, Any]]) -> list[str]:
        same_table = getattr(data, self._TABLE_NAME_ATTRIBUTE, None) == table_name
        cursor_row = self._cursor_position(data, "cursor_row") if same_table else 0
        cursor_column = self._cursor_position(data, "cursor_column") if same_table else 0

        self.configurator.configure(data)
        data.clear(columns=True)
        columns = self.table_presenter.columns_for(table_name, rows)
        labels = PLUGIN_STATUS_LABELS if table_name in PLUGIN_TABLES else {}
        for column in columns:
            data.add_column(labels.get(column, column), key=column)
        for idx, row in enumerate(rows):
            data.add_row(*self.table_presenter.row_cells(table_name, row, columns), key=str(idx))
        setattr(data, self._TABLE_NAME_ATTRIBUTE, table_name)
        if rows and columns:
            data.move_cursor(
                row=min(cursor_row, len(rows) - 1),
                column=min(cursor_column, len(columns) - 1),
                animate=False,
            )
        return columns

    @staticmethod
    def _cursor_position(data: DataTable, attribute: str) -> int:
        value = getattr(data, attribute, 0)
        return value if isinstance(value, int) and value >= 0 else 0
