from __future__ import annotations

from robot_terminal.tui_core.detail.actions.models import TuiDetailScrollCommand


class TuiDetailActionController:
    """TUI 详情面板 action 控制器。"""

    def page_up(self) -> TuiDetailScrollCommand:
        return TuiDetailScrollCommand(direction="page_up")

    def page_down(self) -> TuiDetailScrollCommand:
        return TuiDetailScrollCommand(direction="page_down")
