from __future__ import annotations

from robot_terminal.tui.app.detail.actions import RuntimeDetailActionInvoker
from robot_terminal.tui.app.detail.scroll import RuntimeDetailScrollApplier
from robot_terminal.tui_core.detail.actions import TuiDetailScrollCommand


class RobotTuiDetailMixin:
    """详情面板滚动动作入口。"""

    def apply_detail_scroll_command(self, command: TuiDetailScrollCommand) -> None:
        RuntimeDetailScrollApplier.apply(self, command)

    def action_detail_page_up(self) -> None:
        RuntimeDetailActionInvoker.page_up(self)

    def action_detail_page_down(self) -> None:
        RuntimeDetailActionInvoker.page_down(self)
