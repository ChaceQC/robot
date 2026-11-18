from __future__ import annotations

from collections.abc import Callable
from typing import Any


class LogRefreshStateUpdater:
    """日志刷新后的 TUI 状态更新器。"""

    def __init__(self, *, rows_updater: Callable[[list[dict[str, Any]]], None]) -> None:
        self.rows_updater = rows_updater

    def apply(self, rows: list[dict[str, Any]]) -> None:
        self.rows_updater(rows)
