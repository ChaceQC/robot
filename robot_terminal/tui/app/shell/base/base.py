from __future__ import annotations

from textual.app import App

from robot_terminal.tui.app.actions import RobotTuiActionMixin
from robot_terminal.tui.app.detail import RobotTuiDetailMixin
from robot_terminal.tui.app.events import RobotTuiEventMixin
from robot_terminal.tui.app.navigation import RobotTuiNavigationMixin
from robot_terminal.tui.app.refresh import RobotTuiRefreshMixin
from robot_terminal.tui.app.state import RobotTuiStateMixin
from robot_terminal.tui_core.app.layout import TUI_BINDINGS, TUI_CSS


class RobotTuiBase(
    RobotTuiStateMixin,
    RobotTuiRefreshMixin,
    RobotTuiEventMixin,
    RobotTuiNavigationMixin,
    RobotTuiActionMixin,
    RobotTuiDetailMixin,
    App,
):
    """Robot TUI mixin 组合基类。"""

    CSS = TUI_CSS
    BINDINGS = TUI_BINDINGS
