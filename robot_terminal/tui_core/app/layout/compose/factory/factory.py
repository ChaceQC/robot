from __future__ import annotations

from collections.abc import Iterable

from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Footer, Header, Static

from robot_terminal.tui_core.app.widgets import SingleClickDataTable


def compose_robot_tui() -> Iterable[object]:
    """生成 Robot TUI 布局。"""

    yield Header(show_clock=True)
    yield Static("", id="title")
    with Horizontal(id="body"):
        with Vertical(id="left"):
            yield SingleClickDataTable(id="data")
        with VerticalScroll(id="right"):
            yield Static("", id="detail-title")
            yield Static("", id="detail")
    yield Static("", id="status")
    yield Footer()
