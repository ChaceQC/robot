from __future__ import annotations

from textual.app import ComposeResult

from robot_terminal.tui_core.app.layout import compose_robot_tui


class RobotTuiLayoutAdapter:
    """RobotTui layout 适配器。"""

    @staticmethod
    def compose() -> ComposeResult:
        yield from compose_robot_tui()
