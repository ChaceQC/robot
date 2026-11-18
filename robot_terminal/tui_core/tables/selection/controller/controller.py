from __future__ import annotations

from typing import Any

from robot_terminal.tui_core.logs.state import LogRenderState
from robot_terminal.tui_core.tables.selection.reader import TableSelectionReader


class TuiSelectionController:
    """TUI 表格/日志选择状态控制器。"""

    def __init__(self, *, log_state: LogRenderState, reader: TableSelectionReader | None = None) -> None:
        self.log_state = log_state
        self.reader = reader or TableSelectionReader()

    @staticmethod
    def selected_index(data: Any, rows: list[dict[str, Any]]) -> int | None:
        return TableSelectionReader.selected_index(data, rows)

    def selected_row(self, data: Any, rows: list[dict[str, Any]]) -> dict[str, Any] | None:
        return self.reader.selected_row(data, rows)

    def sync_log_highlight(
        self,
        rows: list[dict[str, Any]],
        cursor_row: int,
        *,
        show_cursor: bool,
    ) -> None:
        self.log_state.sync_highlighted(rows, cursor_row, show_cursor=show_cursor)

    def toggle_log_row(self, rows: list[dict[str, Any]], cursor_row: int) -> bool:
        return self.log_state.toggle_row(rows, cursor_row)
