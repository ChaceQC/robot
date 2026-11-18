from __future__ import annotations

from typing import Any

from robot_terminal.services.database import DbManager
from robot_terminal.tui_core.actions.controllers.table_rows.delete_registry import (
    BusinessTableDeleteRegistry,
)


class BusinessTableRowActions:
    """SQLite 普通业务表行动作策略门面。"""

    def __init__(
        self,
        db: DbManager,
        *,
        delete_registry: BusinessTableDeleteRegistry | None = None,
    ) -> None:
        self.db = db
        self.delete_registry = delete_registry or BusinessTableDeleteRegistry(db)

    def delete(self, table_name: str, row: dict[str, Any]) -> bool:
        return self.delete_registry.delete(table_name, row)
