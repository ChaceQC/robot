from __future__ import annotations

from typing import Any


class RuntimeActionResultApplier:
    """RobotTui runtime action result 应用器。"""

    @staticmethod
    def apply(app: object, result: Any) -> None:
        app.services.refresh_coordinator.apply_action_result(
            result,
            refresh_table=app.refresh_table,
            refresh_logs=app.refresh_logs,
        )
