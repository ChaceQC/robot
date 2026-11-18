from __future__ import annotations

from typing import Any

from robot_terminal.presenters.logs import LogPresenter
from robot_terminal.tui_core.logs.view.loader.events import LogEventsReader
from robot_terminal.tui_core.logs.view.loader.snapshot import LogSnapshotFactory
from robot_terminal.tui_core.logs.view.models import LogRefreshSnapshot


class LogRowsLoader:
    """日志行加载器。"""

    def __init__(
        self,
        *,
        log_presenter: LogPresenter,
        log_bus: Any,
        events_reader: LogEventsReader | None = None,
        snapshot_factory: LogSnapshotFactory | None = None,
    ) -> None:
        self.log_presenter = log_presenter
        self.log_bus = log_bus
        self.events_reader = events_reader or LogEventsReader(log_bus=log_bus)
        self.snapshot_factory = snapshot_factory or LogSnapshotFactory(log_presenter=log_presenter)

    def load(self, *, log_channel: str, log_limit: int) -> LogRefreshSnapshot:
        events = self.events_reader.tail(log_channel=log_channel, log_limit=log_limit)
        return self.snapshot_factory.create(events=events)
