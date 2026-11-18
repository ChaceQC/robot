from __future__ import annotations

from typing import Any

from robot_terminal.services.database import DbManager


class TableRowsSource:
    """SQLite 业务表 rows 数据源。"""

    def __init__(self, *, db: DbManager) -> None:
        self.db = db

    def list_rows(self, *, table_name: str, limit: int) -> list[dict[str, Any]]:
        return self.db.list_rows(table_name, limit)
