from __future__ import annotations

from typing import Any

from robot_terminal.tui_core.app.refresh_coordinator.dispatch.action import ActionResultRefreshDispatcher
from robot_terminal.tui_core.app.refresh_coordinator.dispatch.current import CurrentRefreshDispatcher


class RefreshDispatchController:
    """TUI 刷新分发控制器。"""

    def __init__(
        self,
        *,
        current_dispatcher: CurrentRefreshDispatcher | None = None,
        action_dispatcher: ActionResultRefreshDispatcher | None = None,
    ) -> None:
        self.current_dispatcher = current_dispatcher or CurrentRefreshDispatcher()
        self.action_dispatcher = action_dispatcher or ActionResultRefreshDispatcher()

    def refresh_current(
        self,
        *,
        mode: str,
        refresh_table: Any,
        refresh_logs: Any,
    ) -> None:
        self.current_dispatcher.refresh_current(
            mode=mode,
            refresh_table=refresh_table,
            refresh_logs=refresh_logs,
        )

    def apply_action_result(
        self,
        result: Any,
        *,
        refresh_table: Any,
        refresh_logs: Any,
    ) -> None:
        self.action_dispatcher.apply_action_result(
            result,
            refresh_table=refresh_table,
            refresh_logs=refresh_logs,
        )
