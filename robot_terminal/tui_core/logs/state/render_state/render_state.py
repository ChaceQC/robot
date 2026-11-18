from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from robot_terminal.tui_core.logs.state.models import LogCursorPlan


@dataclass(slots=True)
class LogRenderState:
    """日志 TUI 渲染状态机。

    只管理状态，不操作 Textual widget。
    """

    selected_event_id: int | None = None
    rendered_channel: str | None = None
    rendered_event_ids: list[int] = field(default_factory=list)
    last_cursor_target: int | None = None
    last_show_cursor: bool | None = None

    def reset_render_cache(self) -> None:
        self.rendered_channel = None
        self.rendered_event_ids = []
        self.last_cursor_target = None
        self.last_show_cursor = None

    def same_channel(self, channel: str) -> bool:
        return self.rendered_channel == channel

    def should_rebuild(
        self,
        channel: str,
        new_event_ids: list[int],
        can_append_rows: Callable[[list[int], list[int]], bool],
    ) -> bool:
        return not self.same_channel(channel) or not can_append_rows(self.rendered_event_ids, new_event_ids)

    def append_start(self) -> int:
        return len(self.rendered_event_ids)

    def mark_rendered(self, channel: str, event_ids: list[int], *, reset_cursor_cache: bool = False) -> None:
        self.rendered_channel = channel
        self.rendered_event_ids = list(event_ids)
        if reset_cursor_cache:
            self.last_cursor_target = None
            self.last_show_cursor = None

    def selected_index(self, rows: list[dict]) -> int | None:
        if self.selected_event_id is None:
            return None
        for idx, row in enumerate(rows):
            if row.get("event_id") == self.selected_event_id:
                return idx
        self.selected_event_id = None
        return None

    def sync_highlighted(self, rows: list[dict], row_index: int, *, show_cursor: bool) -> None:
        if not show_cursor:
            return
        if 0 <= row_index < len(rows):
            self.selected_event_id = int(rows[row_index].get("event_id") or 0)

    def toggle_row(self, rows: list[dict], row_index: int) -> bool:
        if row_index < 0 or row_index >= len(rows):
            return False
        event_id = int(rows[row_index].get("event_id") or 0)
        self.selected_event_id = None if self.selected_event_id == event_id else event_id
        return True

    def cursor_plan(self, rows: list[dict], *, changed: bool) -> LogCursorPlan:
        selected_index = self.selected_index(rows)
        if not rows:
            should_update_empty = changed or self.last_cursor_target is not None
            self.last_cursor_target = None
            self.last_show_cursor = False
            return LogCursorPlan(
                target=None,
                show_cursor=False,
                should_move=False,
                should_update_empty_detail=should_update_empty,
            )

        target = selected_index if selected_index is not None else len(rows) - 1
        show_cursor = selected_index is not None
        should_move = changed or target != self.last_cursor_target or show_cursor != self.last_show_cursor
        return LogCursorPlan(target=target, show_cursor=show_cursor, should_move=should_move)

    def mark_cursor(self, plan: LogCursorPlan) -> None:
        self.last_cursor_target = plan.target
        self.last_show_cursor = plan.show_cursor
