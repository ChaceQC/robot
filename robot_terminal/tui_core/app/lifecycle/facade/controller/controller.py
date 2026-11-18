from __future__ import annotations

from collections.abc import Callable
from typing import Any

from robot_terminal.tui_core.app.lifecycle.log_refresh import LifecycleLogRefresher
from robot_terminal.tui_core.app.lifecycle.mount import LifecycleMountScheduler


class TuiLifecycleController:
    """TUI 生命周期刷新控制器门面。"""

    def __init__(self, *, refresh_interval: float = 5.0) -> None:
        self.refresh_interval = refresh_interval
        self.log_refresher = LifecycleLogRefresher()
        self.mount_scheduler = LifecycleMountScheduler(log_refresher=self.log_refresher)

    def mount(
        self,
        *,
        mode_getter: Callable[[], str],
        refresh_current: Callable[[], None],
        refresh_logs: Callable[..., None],
        set_interval: Callable[[float, Callable[[], None]], Any],
    ) -> None:
        self.mount_scheduler.mount(
            refresh_interval=self.refresh_interval,
            mode_getter=mode_getter,
            refresh_current=refresh_current,
            refresh_logs=refresh_logs,
            set_interval=set_interval,
        )

    @staticmethod
    def refresh_logs_if_needed(
        *,
        mode_getter: Callable[[], str],
        refresh_logs: Callable[..., None],
    ) -> None:
        LifecycleLogRefresher.refresh_if_needed(mode_getter=mode_getter, refresh_logs=refresh_logs)
