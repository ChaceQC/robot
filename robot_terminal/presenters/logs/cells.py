from __future__ import annotations

from typing import Any

from rich.text import Text

from robot_terminal.presenters.logs.constants import LOG_COLUMN_WIDTHS, LOG_RAW_EVENT_MAX_LEN
from robot_terminal.services.shared import log_cell, text_cell


class LogCellPresenter:
    """日志 DataTable 行单元格展示模型。"""

    @staticmethod
    def row_cells(row: dict[str, Any]) -> list[Text]:
        raw_event = bool(row.get("raw_event"))
        return [
            text_cell(row["time"], max_len=LOG_COLUMN_WIDTHS["time"]),
            text_cell(row["level"], max_len=LOG_COLUMN_WIDTHS["level"]),
            text_cell(row["channel"], max_len=LOG_COLUMN_WIDTHS["channel"]),
            text_cell(row["source"], max_len=LOG_COLUMN_WIDTHS["source"]),
            log_cell(
                row["message"],
                max_len=LOG_RAW_EVENT_MAX_LEN if raw_event else None,
                raw_event=raw_event,
                alert=bool(row.get("alert")),
            ),
        ]
