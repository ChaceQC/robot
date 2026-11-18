from __future__ import annotations

from textual.widgets import DataTable


class BusinessTableConfigurator:
    """SQLite 业务表 DataTable 配置器。"""

    @staticmethod
    def configure(data: DataTable) -> None:
        setattr(data, "single_click_select", False)
        data.show_cursor = True
        data.cursor_type = "row"
