from __future__ import annotations

from textual import events
from textual.message import Message as TextualMessage
from textual.widgets import DataTable


class SingleClickDataTable(DataTable):
    """支持日志表格单击即切换选中状态的 DataTable。"""

    class RowClicked(TextualMessage):
        def __init__(self, data_table: "SingleClickDataTable", cursor_row: int) -> None:
            self.data_table = data_table
            self.cursor_row = cursor_row
            super().__init__()

    single_click_select = False

    async def _on_click(self, event: events.Click) -> None:
        meta = event.style.meta
        if self.single_click_select and self.cursor_type == "row":
            row_index = meta.get("row")
            column_index = meta.get("column")
            if isinstance(row_index, int) and isinstance(column_index, int) and row_index >= 0:
                event.stop()
                self.post_message(SingleClickDataTable.RowClicked(self, row_index))
                return
        await super()._on_click(event)
