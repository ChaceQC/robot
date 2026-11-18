from __future__ import annotations

import copy
import logging
import sys
from logging.handlers import QueueHandler, RotatingFileHandler

from robot_core.observability.logger.events import LogBus, LogEvent


class SafeRotatingFileHandler(RotatingFileHandler):
    """Windows 进程占用日志文件时不中断日志写入。"""

    def doRollover(self) -> None:
        try:
            super().doRollover()
        except PermissionError:
            if self.stream is None or self.stream.closed:
                self.stream = self._open()

    def handleError(self, record: logging.LogRecord) -> None:
        exc_type, exc, _ = sys.exc_info()
        if exc_type is PermissionError or isinstance(exc, PermissionError):
            return
        super().handleError(record)


class MemoryLogHandler(logging.Handler):
    """把 logging record 发布到内存 LogBus。"""

    def __init__(self, log_bus: LogBus) -> None:
        super().__init__()
        self.log_bus = log_bus

    def emit(self, record: logging.LogRecord) -> None:
        if getattr(record, "skip_memory_log", False):
            return
        try:
            self.log_bus.publish(
                LogEvent(
                    channel=self.log_bus.channel_for(record),
                    level=record.levelname,
                    message=record.getMessage(),
                    created=record.created,
                    logger_name=record.name,
                )
            )
        except Exception:
            self.handleError(record)


class LocalQueueHandler(QueueHandler):
    """进程内日志队列，不在业务线程提前格式化 record。"""

    def prepare(self, record: logging.LogRecord) -> logging.LogRecord:
        prepared = copy.copy(record)
        if isinstance(record.args, dict):
            prepared.args = dict(record.args)
        elif isinstance(record.args, tuple):
            prepared.args = tuple(record.args)
        return prepared
