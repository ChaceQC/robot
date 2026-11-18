from __future__ import annotations

from collections.abc import Callable


class LifecycleLogRefresher:
    """logs mode 条件刷新器。"""

    @staticmethod
    def refresh_if_needed(
        *,
        mode_getter: Callable[[], str],
        refresh_logs: Callable[..., None],
    ) -> None:
        if mode_getter() == "logs":
            refresh_logs(preserve_cursor=True)
