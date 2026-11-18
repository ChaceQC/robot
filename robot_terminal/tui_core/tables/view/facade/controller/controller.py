from __future__ import annotations

from typing import Any

from robot_terminal.services.database import DbManager
from robot_terminal.tui_core.logs.state import LogRenderState
from robot_terminal.tui_core.tables.renderer import DataTableRenderer
from robot_terminal.tui_core.tables.view.loader import TableRowsLoader
from robot_terminal.tui_core.tables.view.render import TableViewRenderer


class TuiTableViewController:
    """SQLite 业务表视图刷新控制器门面。"""

    def __init__(
        self,
        *,
        db: DbManager,
        log_state: LogRenderState,
        table_renderer: DataTableRenderer,
    ) -> None:
        self.db = db
        self.log_state = log_state
        self.table_renderer = table_renderer
        self.loader = TableRowsLoader(db=db)
        self.renderer = TableViewRenderer(log_state=log_state, table_renderer=table_renderer)

    def refresh(
        self,
        *,
        data: Any,
        table_name: str,
        limit: int,
    ) -> list[dict[str, Any]]:
        rows = self.loader.load(table_name=table_name, limit=limit)
        self.renderer.render(data=data, table_name=table_name, rows=rows)
        return rows
