from __future__ import annotations

from collections.abc import Callable
from typing import Any

from robot_terminal.tui_core.app.lifecycle.log_refresh import LifecycleLogRefresher


class LifecycleMountScheduler:
    """TUI mount 初始刷新和定时器注册器。"""

    def __init__(self, *, log_refresher: LifecycleLogRefresher) -> None:
        self.log_refresher = log_refresher

    def mount(
        self,
        *,
        refresh_interval: float,
        mode_getter: Callable[[], str],
        refresh_current: Callable[[], None],
        refresh_logs: Callable[..., None],
        set_interval: Callable[[float, Callable[[], None]], Any],
    ) -> None:
        refresh_current()
        set_interval(
            refresh_interval,
            lambda: self.log_refresher.refresh_if_needed(mode_getter=mode_getter, refresh_logs=refresh_logs),
        )
