from __future__ import annotations

from typing import Any

from robot_terminal.tui.app.state.context import RuntimeActionContextAdapter
from robot_terminal.tui.app.state.navigation import RuntimeNavigationStateAdapter
from robot_terminal.tui.app.state.rows import RuntimeRowsAdapter
from robot_terminal.tui.app.state.selection import RuntimeSelectionAdapter
from robot_terminal.tui_core.actions.context import TuiActionContext
from robot_terminal.tui_core.navigation.state import TuiNavigationState


class RobotTuiStateMixin:
    """TUI App 状态与 action 上下文入口。"""

    def navigation_state(self) -> TuiNavigationState:
        return RuntimeNavigationStateAdapter.navigation_state(self)

    def apply_navigation_state(self, state: TuiNavigationState) -> None:
        RuntimeNavigationStateAdapter.apply_navigation_state(self, state)

    def update_rows(self, rows: list[dict[str, Any]]) -> None:
        RuntimeRowsAdapter.update_rows(self, rows)

    def action_context(self) -> TuiActionContext:
        return RuntimeActionContextAdapter.action_context(self)

    def selected_index(self) -> int | None:
        return RuntimeSelectionAdapter.selected_index(self)

    def selected_row(self) -> dict[str, Any] | None:
        return RuntimeSelectionAdapter.selected_row(self)
