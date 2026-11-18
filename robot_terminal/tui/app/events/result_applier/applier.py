from __future__ import annotations

from robot_terminal.tui_core.logs.row_events import TuiRowEventResult


class RuntimeRowEventResultApplier:
    """RobotTui runtime row event 结果应用器。"""

    @staticmethod
    def apply(app: object, result: TuiRowEventResult) -> None:
        if result.detail_index is not None:
            app.update_detail(result.detail_index)
        if result.refresh == "logs":
            app.refresh_logs()
