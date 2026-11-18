from __future__ import annotations

from collections.abc import Callable
from typing import Any


class TableRefreshStateUpdater:
    """业务表刷新后的 TUI 状态更新器。"""

    def __init__(
        self,
        *,
        rows_updater: Callable[[list[dict[str, Any]]], None],
        detail_updater: Callable[[int | None], None],
    ) -> None:
        self.rows_updater = rows_updater
        self.detail_updater = detail_updater

    def apply(self, rows: list[dict[str, Any]], *, selected_index: int | None = None) -> None:
        self.rows_updater(rows)
        if selected_index is None or selected_index < 0 or selected_index >= len(rows):
            selected_index = 0
        self.detail_updater(selected_index)
