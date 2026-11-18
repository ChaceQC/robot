from __future__ import annotations

from typing import Any


class RuntimeSelectionAdapter:
    """RobotTui runtime 当前行选择适配器。"""

    @staticmethod
    def selected_index(app: object) -> int | None:
        return app.services.action_contexts.selected_index(app.services.widget_resolver.data(), app.rows)

    @staticmethod
    def selected_row(app: object) -> dict[str, Any] | None:
        return app.services.action_contexts.selected_row(app.services.widget_resolver.data(), app.rows)
