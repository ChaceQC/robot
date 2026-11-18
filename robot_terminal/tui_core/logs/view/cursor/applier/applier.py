from __future__ import annotations

from collections.abc import Callable

from robot_terminal.tui_core.app.widgets import SingleClickDataTable
from robot_terminal.tui_core.logs.state import LogCursorPlan


class LogCursorApplier:
    """日志表 cursor plan 应用器。"""

    def __init__(self, *, detail_updater: Callable[[int | None], None]) -> None:
        self.detail_updater = detail_updater

    def apply_empty(self, data: SingleClickDataTable, *, plan: LogCursorPlan) -> None:
        data.show_cursor = False
        if plan.should_update_empty_detail:
            self.detail_updater(0)

    def apply_rows(
        self,
        data: SingleClickDataTable,
        *,
        plan: LogCursorPlan,
        default_to_message_column: bool,
    ) -> bool:
        data.show_cursor = plan.show_cursor
        if not plan.should_move or plan.target is None:
            return False
        if default_to_message_column:
            data.move_cursor(row=plan.target, column=data.get_column_index("message"), animate=False, scroll=False)
        else:
            data.move_cursor(row=plan.target, animate=False, scroll=False)
        self.detail_updater(plan.target)
        return True
