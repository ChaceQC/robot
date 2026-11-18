from __future__ import annotations

from typing import Any

from rich.text import Text

from robot_terminal.services.shared import text_cell


class TableCellPresenter:
    """SQLite 业务表 DataTable 行单元格展示模型。"""

    @staticmethod
    def row_cells(table_name: str, row: dict[str, Any], columns: list[str]) -> list[Text]:
        return [
            text_cell(row.get(col), max_len=80 if col == "description" else 40)
            for col in columns
        ]
