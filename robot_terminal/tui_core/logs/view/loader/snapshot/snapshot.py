from __future__ import annotations

from typing import Any

from robot_terminal.presenters.logs import LogPresenter
from robot_terminal.tui_core.logs.view.models import LogRefreshSnapshot


class LogSnapshotFactory:
    """日志刷新快照构建器。"""

    def __init__(self, *, log_presenter: LogPresenter) -> None:
        self.log_presenter = log_presenter

    def create(self, *, events: list[dict[str, Any]]) -> LogRefreshSnapshot:
        rows = self.log_presenter.rows_from_events(events)
        event_ids = self.log_presenter.event_ids(rows)
        return LogRefreshSnapshot(rows=rows, event_ids=event_ids)
