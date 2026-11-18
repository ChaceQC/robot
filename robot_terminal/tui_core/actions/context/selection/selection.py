from __future__ import annotations

from typing import Any


class ActionSelectionResolver:
    """TUI action 当前行选择解析器。"""

    @staticmethod
    def selected_index(data: Any, rows: list[dict[str, Any]]) -> int | None:
        cursor_row = getattr(data, "cursor_row", None)
        if cursor_row is None:
            return None
        if cursor_row < 0 or cursor_row >= len(rows):
            return None
        return int(cursor_row)

    def selected_row(self, data: Any, rows: list[dict[str, Any]]) -> dict[str, Any] | None:
        index = self.selected_index(data, rows)
        return None if index is None else rows[index]
