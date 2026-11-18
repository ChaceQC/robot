from __future__ import annotations

from typing import Any


class RuntimeRowsAdapter:
    """RobotTui runtime rows 适配器。"""

    @staticmethod
    def update_rows(app: object, rows: list[dict[str, Any]]) -> None:
        app.rows = rows
