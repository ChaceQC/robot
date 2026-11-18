from __future__ import annotations

from typing import Any

from robot_terminal.tui_core.logs.state import LogRenderState
from robot_terminal.tui_core.tables.renderer import DataTableRenderer
from robot_terminal.tui_core.tables.view.render.cache import TableRenderCacheResetter


class TableViewRenderer:
    """SQLite 业务表视图渲染应用器。"""

    def __init__(
        self,
        *,
        log_state: LogRenderState,
        table_renderer: DataTableRenderer,
        cache_resetter: TableRenderCacheResetter | None = None,
    ) -> None:
        self.log_state = log_state
        self.table_renderer = table_renderer
        self.cache_resetter = cache_resetter or TableRenderCacheResetter(log_state=log_state)

    def render(self, *, data: Any, table_name: str, rows: list[dict[str, Any]]) -> None:
        self.cache_resetter.reset()
        self.table_renderer.render_business_table(data, table_name, rows)
