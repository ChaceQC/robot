from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class LogCursorPlan:
    target: int | None
    show_cursor: bool
    should_move: bool
    should_update_empty_detail: bool = False
