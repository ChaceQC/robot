from __future__ import annotations

from textual.widgets import DataTable


class LogTableConfigurator:
    """日志 DataTable 配置器。"""

    @staticmethod
    def configure(data: DataTable) -> None:
        setattr(data, "single_click_select", True)
        data.cursor_type = "row"
