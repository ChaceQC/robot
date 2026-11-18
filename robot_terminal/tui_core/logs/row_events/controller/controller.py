from __future__ import annotations

from typing import Any

from robot_terminal.tui_core.logs.row_events.models import TuiRowEventResult
from robot_terminal.tui_core.tables.selection import TuiSelectionController


class TuiRowEventController:
    """TUI 表格行事件控制器。"""

    def __init__(self, *, selection: TuiSelectionController) -> None:
        self.selection = selection

    def highlighted(
        self,
        *,
        mode: str,
        rows: list[dict[str, Any]],
        cursor_row: int,
        show_cursor: bool,
    ) -> TuiRowEventResult:
        if mode == "logs":
            self.selection.sync_log_highlight(rows, cursor_row, show_cursor=show_cursor)
        return TuiRowEventResult(detail_index=cursor_row)

    def selected(
        self,
        *,
        mode: str,
        rows: list[dict[str, Any]],
        cursor_row: int,
    ) -> TuiRowEventResult:
        if mode != "logs":
            return TuiRowEventResult(detail_index=cursor_row)
        if self.selection.toggle_log_row(rows, cursor_row):
            return TuiRowEventResult(refresh="logs")
        return TuiRowEventResult()

    def clicked(
        self,
        *,
        mode: str,
        rows: list[dict[str, Any]],
        cursor_row: int,
    ) -> TuiRowEventResult:
        return self.selected(mode=mode, rows=rows, cursor_row=cursor_row)
