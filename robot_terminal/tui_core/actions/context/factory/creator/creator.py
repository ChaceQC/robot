from __future__ import annotations

from typing import Any

from robot_terminal.tui_core.actions.context.models import TuiActionContext
from robot_terminal.tui_core.actions.context.selection import ActionSelectionResolver


class ActionContextCreator:
    """TUI action 上下文创建器。"""

    def __init__(self, selection: ActionSelectionResolver) -> None:
        self.selection = selection

    def create(
        self,
        *,
        mode: str,
        table_name: str,
        log_channel: str,
        data: Any,
        rows: list[dict[str, Any]],
    ) -> TuiActionContext:
        index = self.selection.selected_index(data, rows)
        return TuiActionContext(
            mode=mode,
            table_name=table_name,
            log_channel=log_channel,
            row=None if index is None else rows[index],
            row_index=index,
        )
