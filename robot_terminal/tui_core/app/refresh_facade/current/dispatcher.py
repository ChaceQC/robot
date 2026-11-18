from __future__ import annotations

from collections.abc import Callable

from robot_terminal.tui_core.app.refresh_facade.context import TuiAppRefreshContext


class CurrentRefreshDispatcher:
    """当前模式刷新分发器。"""

    @staticmethod
    def refresh(
        context: TuiAppRefreshContext,
        *,
        refresh_table: Callable[[], None],
        refresh_logs: Callable[[], None],
    ) -> None:
        context.services.refresh_coordinator.refresh_current(
            mode=context.mode_getter(),
            refresh_table=refresh_table,
            refresh_logs=refresh_logs,
        )
