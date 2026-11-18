from __future__ import annotations

from collections.abc import Callable
from typing import Any

from robot_terminal.tui_core.app.widgets import SingleClickDataTable
from robot_terminal.tui_core.logs.scroll import DataTableScrollController
from robot_terminal.tui_core.logs.state import LogRenderState
from robot_terminal.tui_core.logs.view.cursor.applier import LogCursorApplier


class LogCursorDetailSynchronizer:
    """日志表游标、详情和横向滚动同步器。"""

    def __init__(
        self,
        *,
        log_state: LogRenderState,
        scroll_controller: DataTableScrollController,
        detail_updater: Callable[[int | None], None],
        call_after_refresh: Callable[..., Any],
        cursor_applier: LogCursorApplier | None = None,
    ) -> None:
        self.log_state = log_state
        self.scroll_controller = scroll_controller
        self.detail_updater = detail_updater
        self.call_after_refresh = call_after_refresh
        self.cursor_applier = cursor_applier or LogCursorApplier(detail_updater=detail_updater)

    def sync(
        self,
        data: SingleClickDataTable,
        *,
        rows: list[dict[str, Any]],
        changed: bool,
        horizontal_scroll_x: float | None = None,
        default_to_message_column: bool = False,
    ) -> None:
        plan = self.log_state.cursor_plan(rows, changed=changed)
        if not rows:
            self.cursor_applier.apply_empty(data, plan=plan)
            self.restore_scroll(
                data,
                horizontal_scroll_x=horizontal_scroll_x,
                default_to_message_column=default_to_message_column,
            )
            return

        moved = self.cursor_applier.apply_rows(
            data,
            plan=plan,
            default_to_message_column=default_to_message_column,
        )
        if moved:
            self.log_state.mark_cursor(plan)
        self.restore_scroll(
            data,
            horizontal_scroll_x=horizontal_scroll_x,
            default_to_message_column=default_to_message_column,
        )

    def restore_scroll(
        self,
        data: SingleClickDataTable,
        *,
        horizontal_scroll_x: float | None,
        default_to_message_column: bool,
    ) -> None:
        self.scroll_controller.restore_vertical_cursor_scroll(data, self.call_after_refresh)
        self.scroll_controller.restore_horizontal_scroll(
            data,
            self.call_after_refresh,
            horizontal_scroll_x,
            default_to_message_column=default_to_message_column,
        )
