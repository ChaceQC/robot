from __future__ import annotations

from typing import Any


class CurrentRefreshDispatcher:
    """当前视图刷新分发器。"""

    @staticmethod
    def refresh_current(
        *,
        mode: str,
        refresh_table: Any,
        refresh_logs: Any,
    ) -> None:
        if mode == "logs":
            refresh_logs()
        else:
            refresh_table()
