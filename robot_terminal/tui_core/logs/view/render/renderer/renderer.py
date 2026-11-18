from __future__ import annotations

from collections.abc import Callable

from robot_terminal.tui_core.app.widgets import SingleClickDataTable
from robot_terminal.tui_core.logs.state import LogRenderState
from robot_terminal.tui_core.logs.view.models import LogRefreshSnapshot
from robot_terminal.tui_core.logs.view.render.planner import LogRefreshRenderPlanner
from robot_terminal.tui_core.tables.renderer import DataTableRenderer


class LogRefreshRenderer:
    """日志刷新渲染应用器。"""

    def __init__(
        self,
        *,
        log_state: LogRenderState,
        table_renderer: DataTableRenderer,
        can_append_rows: Callable[[list[int], list[int]], bool],
        planner: LogRefreshRenderPlanner | None = None,
    ) -> None:
        self.log_state = log_state
        self.table_renderer = table_renderer
        self.can_append_rows = can_append_rows
        self.planner = planner or LogRefreshRenderPlanner(can_append_rows=can_append_rows)

    def configure_table(self, data: SingleClickDataTable) -> None:
        self.table_renderer.configure_log_table(data)

    def apply(
        self,
        *,
        data: SingleClickDataTable,
        log_channel: str,
        snapshot: LogRefreshSnapshot,
    ) -> bool:
        plan = self.planner.plan(
            log_state=self.log_state,
            log_channel=log_channel,
            event_ids=snapshot.event_ids,
        )
        if plan.action == "rebuild":
            self.table_renderer.rebuild_log_table(data, snapshot.rows)
            self.log_state.mark_rendered(log_channel, snapshot.event_ids, reset_cursor_cache=True)
            return True

        if plan.action == "append":
            self.table_renderer.append_log_rows(data, snapshot.rows[plan.append_start :])
            self.log_state.mark_rendered(log_channel, snapshot.event_ids)
            return True

        return False
