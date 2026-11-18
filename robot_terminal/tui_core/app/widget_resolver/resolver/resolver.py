from __future__ import annotations

from textual.containers import VerticalScroll
from textual.widgets import Static

from robot_terminal.tui_core.app.widget_resolver.models import TuiDetailWidgets, TuiMainWidgets
from robot_terminal.tui_core.app.widget_resolver.query import WidgetQuery
from robot_terminal.tui_core.app.widgets import SingleClickDataTable


class TuiWidgetResolver:
    """TUI widget 查询解析器。"""

    def __init__(self, *, query_one: WidgetQuery) -> None:
        self.query_one = query_one

    def main(self) -> TuiMainWidgets:
        return TuiMainWidgets(
            title=self.title(),
            status=self.status(),
            data=self.data(),
        )

    def detail(self) -> TuiDetailWidgets:
        return TuiDetailWidgets(
            title=self.detail_title(),
            content=self.detail_content(),
        )

    def title(self) -> Static:
        return self.query_one("#title", Static)

    def status(self) -> Static:
        return self.query_one("#status", Static)

    def data(self) -> SingleClickDataTable:
        return self.query_one("#data", SingleClickDataTable)

    def detail_title(self) -> Static:
        return self.query_one("#detail-title", Static)

    def detail_content(self) -> Static:
        return self.query_one("#detail", Static)

    def detail_container(self) -> VerticalScroll:
        return self.query_one("#right", VerticalScroll)
