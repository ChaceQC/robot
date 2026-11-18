from __future__ import annotations

from typing import Any


class ActionResultRefreshDispatcher:
    """action result 刷新分发器。"""

    @staticmethod
    def apply_action_result(
        result: Any,
        *,
        refresh_table: Any,
        refresh_logs: Any,
    ) -> None:
        refresh = getattr(result, "refresh", "none")
        if refresh == "table":
            refresh_table()
        elif refresh == "logs":
            refresh_logs()
