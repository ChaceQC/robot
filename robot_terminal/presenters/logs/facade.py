from __future__ import annotations

from typing import Any, Iterable

from rich.text import Text

from robot_core.observability import logger as robot_logger
from robot_terminal.presenters.logs.cells import LogCellPresenter
from robot_terminal.presenters.logs.constants import LOG_COLUMNS, LOG_ORDER
from robot_terminal.presenters.logs.detail import LogDetailPresenter
from robot_terminal.presenters.logs.rows import LogRowPresenter
from robot_terminal.presenters.logs.status import LogStatusPresenter


class LogPresenter:
    """日志 TUI 展示模型门面。"""

    columns = LOG_COLUMNS
    log_order = LOG_ORDER

    @staticmethod
    def event_to_row(event: robot_logger.LogEvent) -> dict[str, Any]:
        return LogRowPresenter.event_to_row(event)

    def rows_from_events(self, events: Iterable[robot_logger.LogEvent]) -> list[dict[str, Any]]:
        return LogRowPresenter.rows_from_events(events)

    @staticmethod
    def event_ids(rows: Iterable[dict[str, Any]]) -> list[int]:
        return LogRowPresenter.event_ids(rows)

    @staticmethod
    def can_append_rows(old_ids: list[int], new_ids: list[int]) -> bool:
        return LogRowPresenter.can_append_rows(old_ids, new_ids)

    @staticmethod
    def row_cells(row: dict[str, Any]) -> list[Text]:
        return LogCellPresenter.row_cells(row)

    @staticmethod
    def detail(
        channel: str,
        row: dict[str, Any] | None,
        selected_event_id: int | None,
    ) -> tuple[str, Text]:
        return LogDetailPresenter.detail(channel, row, selected_event_id)

    @staticmethod
    def status_text() -> str:
        return LogStatusPresenter.text()
