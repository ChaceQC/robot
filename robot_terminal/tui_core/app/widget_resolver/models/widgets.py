from __future__ import annotations

from dataclasses import dataclass

from textual.widgets import Static

from robot_terminal.tui_core.app.widgets import SingleClickDataTable


@dataclass(frozen=True, slots=True)
class TuiMainWidgets:
    """TUI 主区域 widget 组合。"""

    title: Static
    status: Static
    data: SingleClickDataTable


@dataclass(frozen=True, slots=True)
class TuiDetailWidgets:
    """TUI 详情区域 widget 组合。"""

    title: Static
    content: Static
