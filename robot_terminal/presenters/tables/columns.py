from __future__ import annotations

from typing import Any

from robot_terminal.services.shared import TABLE_COLUMNS


class TableColumnPresenter:
    """SQLite 业务表列选择展示模型。"""

    @staticmethod
    def columns_for(table_name: str, rows: list[dict[str, Any]]) -> list[str]:
        return TABLE_COLUMNS.get(table_name) or (list(rows[0].keys()) if rows else [])
