from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from robot_terminal.tui_core.logs.state import LogRenderState


LogRefreshRenderAction = Literal["rebuild", "append", "none"]


@dataclass(frozen=True, slots=True)
class LogRefreshRenderPlan:
    """日志刷新渲染计划。"""

    action: LogRefreshRenderAction
    append_start: int = 0
    reset_cursor_cache: bool = False

    @property
    def changed(self) -> bool:
        return self.action != "none"


class LogRefreshRenderPlanner:
    """日志刷新渲染策略。"""

    def __init__(self, *, can_append_rows: Callable[[list[int], list[int]], bool]) -> None:
        self.can_append_rows = can_append_rows

    def plan(
        self,
        *,
        log_state: LogRenderState,
        log_channel: str,
        event_ids: list[int],
    ) -> LogRefreshRenderPlan:
        old_ids = log_state.rendered_event_ids
        if log_state.should_rebuild(log_channel, event_ids, self.can_append_rows):
            return LogRefreshRenderPlan(action="rebuild", reset_cursor_cache=True)
        if len(event_ids) > len(old_ids):
            return LogRefreshRenderPlan(action="append", append_start=log_state.append_start())
        return LogRefreshRenderPlan(action="none")
