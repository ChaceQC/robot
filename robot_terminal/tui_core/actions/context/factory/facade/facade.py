from __future__ import annotations

from typing import Any

from robot_terminal.tui_core.actions.context.factory.creator import ActionContextCreator
from robot_terminal.tui_core.actions.context.models import TuiActionContext
from robot_terminal.tui_core.actions.context.selection import ActionSelectionResolver


class TuiActionContextFactory:
    """TUI action 上下文工厂门面。"""

    def __init__(
        self,
        selection: ActionSelectionResolver | None = None,
        *,
        creator: ActionContextCreator | None = None,
    ) -> None:
        self.selection = selection or ActionSelectionResolver()
        self.creator = creator or ActionContextCreator(self.selection)

    def selected_index(self, data: Any, rows: list[dict[str, Any]]) -> int | None:
        return self.selection.selected_index(data, rows)

    def selected_row(self, data: Any, rows: list[dict[str, Any]]) -> dict[str, Any] | None:
        return self.selection.selected_row(data, rows)

    def create(
        self,
        *,
        mode: str,
        table_name: str,
        log_channel: str,
        data: Any,
        rows: list[dict[str, Any]],
    ) -> TuiActionContext:
        return self.creator.create(
            mode=mode,
            table_name=table_name,
            log_channel=log_channel,
            data=data,
            rows=rows,
        )
