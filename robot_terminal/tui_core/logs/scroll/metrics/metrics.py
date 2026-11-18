from __future__ import annotations

from textual.widgets import DataTable

from robot_terminal.presenters.logs.constants import LOG_COLUMNS, LOG_COLUMN_WIDTHS


class DataTableScrollMetrics:
    """Textual DataTable 横向滚动指标读取器。"""

    @staticmethod
    def current_horizontal_scroll(data: DataTable) -> float:
        current_x = getattr(data, "scroll_x", 0) or 0
        target_x = getattr(data, "scroll_target_x", 0) or 0
        return float(current_x if current_x is not None else target_x or 0)

    @staticmethod
    def message_column_scroll_x(data: DataTable) -> float:
        try:
            message_column = data.get_column_index("message")
            region = data._get_column_region(message_column)
            return float(max(0, region.x))
        except Exception:
            padding = int(getattr(data, "cell_padding", 1) or 0)
            previous_columns = LOG_COLUMNS[: LOG_COLUMNS.index("message")]
            return float(
                sum(LOG_COLUMN_WIDTHS[column] + 2 * padding for column in previous_columns)
            )
