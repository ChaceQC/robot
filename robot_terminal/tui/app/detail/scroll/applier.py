from __future__ import annotations

from robot_terminal.tui_core.detail.actions import TuiDetailScrollCommand


class RuntimeDetailScrollApplier:
    """RobotTui runtime detail scroll 命令应用器。"""

    @staticmethod
    def apply(app: object, command: TuiDetailScrollCommand) -> None:
        detail_container = app.services.widget_resolver.detail_container()
        if command.direction == "page_up":
            detail_container.scroll_page_up(animate=command.animate)
        elif command.direction == "page_down":
            detail_container.scroll_page_down(animate=command.animate)
