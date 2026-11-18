from __future__ import annotations

from textual.widgets import DataTable

from robot_terminal.tui.app.events.invoker import RuntimeRowEventInvoker
from robot_terminal.tui.app.events.result_applier import RuntimeRowEventResultApplier
from robot_terminal.tui_core.app.widgets import SingleClickDataTable
from robot_terminal.tui_core.logs.row_events import TuiRowEventResult


class RobotTuiEventMixin:
    """DataTable 行事件入口。"""

    def apply_row_event_result(self, result: TuiRowEventResult) -> None:
        RuntimeRowEventResultApplier.apply(self, result)

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        self.apply_row_event_result(RuntimeRowEventInvoker.highlighted(self, event))

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        self.apply_row_event_result(RuntimeRowEventInvoker.selected(self, event))

    def on_single_click_data_table_row_clicked(
        self,
        event: SingleClickDataTable.RowClicked,
    ) -> None:
        self.apply_row_event_result(RuntimeRowEventInvoker.clicked(self, event))
