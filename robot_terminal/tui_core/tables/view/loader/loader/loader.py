from __future__ import annotations

from typing import Any

from robot_terminal.services.database import DbManager
from robot_terminal.tui_core.tables.view.loader.source import TableRowsSource


class TableRowsLoader:
    """SQLite 业务表 rows 加载器。"""

    def __init__(self, *, db: DbManager, source: TableRowsSource | None = None) -> None:
        self.db = db
        self.source = source or TableRowsSource(db=db)

    def load(self, *, table_name: str, limit: int) -> list[dict[str, Any]]:
        return self.source.list_rows(table_name=table_name, limit=limit)
