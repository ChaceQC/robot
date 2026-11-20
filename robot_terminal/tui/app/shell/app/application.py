from __future__ import annotations

import threading

from textual.app import ComposeResult
from textual.message import Message

from robot_core.observability import logger as robot_logger
from robot_terminal.services.database import DbManager
from robot_terminal.tui.app.shell.base import RobotTuiBase
from robot_terminal.tui.app.shell.initializer import RobotTuiInitializer
from robot_terminal.tui.app.shell.layout import RobotTuiLayoutAdapter
from robot_terminal.tui.app.shell.lifecycle import RobotTuiLifecycleAdapter
from robot_terminal.tui.app.shell.services import RobotTuiServiceAssembler


class LogBusEventArrived(Message):
    """LogBus 新事件通知，用于把日志刷新切回 Textual 主线程。"""


class RobotTui(RobotTuiBase):
    """Robot TUI Textual App。"""

    def __init__(
        self,
        table: str = "plugin_state",
        *,
        mode: str = "table",
        log_channel: str = "message",
        db: DbManager | None = None,
    ) -> None:
        super().__init__()
        self._log_refresh_lock = threading.RLock()
        self._log_refresh_message_pending = False
        self._pending_log_channels: set[str] = set()
        self._log_event_unsubscribe = None
        RobotTuiInitializer.initialize(self, table=table, mode=mode, log_channel=log_channel)
        RobotTuiServiceAssembler.assemble(self, db=db if db is not None else DbManager())

    def compose(self) -> ComposeResult:
        yield from RobotTuiLayoutAdapter.compose()

    def on_mount(self) -> None:
        RobotTuiLifecycleAdapter.mount(self)
        self._subscribe_realtime_logs()

    def on_unmount(self) -> None:
        self._unsubscribe_realtime_logs()

    def _subscribe_realtime_logs(self) -> None:
        if self._log_event_unsubscribe is not None:
            return
        self._log_event_unsubscribe = robot_logger.log_bus.subscribe(self._post_realtime_log_refresh)

    def _unsubscribe_realtime_logs(self) -> None:
        unsubscribe = self._log_event_unsubscribe
        self._log_event_unsubscribe = None
        if callable(unsubscribe):
            unsubscribe()

    def _post_realtime_log_refresh(self, event: robot_logger.LogEvent) -> None:
        with self._log_refresh_lock:
            self._pending_log_channels.add(event.channel)
            if self._log_refresh_message_pending:
                return
            self._log_refresh_message_pending = True
        try:
            self.post_message(LogBusEventArrived())
        except Exception:
            with self._log_refresh_lock:
                self._log_refresh_message_pending = False

    def on_log_bus_event_arrived(self, _: LogBusEventArrived) -> None:
        with self._log_refresh_lock:
            channels = set(self._pending_log_channels)
            self._pending_log_channels.clear()
            self._log_refresh_message_pending = False
        if not self._should_realtime_refresh_logs(channels):
            return
        self.refresh_logs(preserve_cursor=True)

    def _should_realtime_refresh_logs(self, channels: set[str]) -> bool:
        if self.mode != "logs":
            return False
        return self.log_channel == "all" or self.log_channel in channels
