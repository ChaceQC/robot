from __future__ import annotations

import atexit
import logging
import queue
import sys
from logging.handlers import QueueListener, RotatingFileHandler

from robot_core.foundation.paths import LOG_DIR, ensure_runtime_dirs
from robot_core.observability.logger.events import LogBus
from robot_core.observability.logger.filters import NoiseFilter
from robot_core.observability.logger.formatters import ColorFormatter
from robot_core.observability.logger.handlers import LocalQueueHandler, MemoryLogHandler, SafeRotatingFileHandler


log_bus = LogBus()
_console_enabled = True
_file_listener: QueueListener | None = None
_file_queue: queue.SimpleQueue[logging.LogRecord] | None = None


def _stop_file_listener() -> None:
    global _file_listener
    listener = _file_listener
    _file_listener = None
    if listener is not None:
        listener.stop()


def setup_logging(level: str = "INFO") -> logging.Logger:
    global _file_listener, _file_queue
    ensure_runtime_dirs()
    root = logging.getLogger("robot")
    if root.handlers:
        return root

    numeric_level = getattr(logging, level.upper(), logging.INFO)
    root.setLevel(logging.DEBUG)
    root.propagate = False

    console = logging.StreamHandler(sys.stdout)
    console.setLevel(numeric_level)
    console.setFormatter(ColorFormatter("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S"))
    console.addFilter(NoiseFilter())

    info_file = SafeRotatingFileHandler(LOG_DIR / "robot.log", maxBytes=1024 * 1024, backupCount=5, encoding="utf-8")
    info_file.setLevel(logging.INFO)
    info_file.setFormatter(logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))

    debug_file = SafeRotatingFileHandler(LOG_DIR / "debug.log", maxBytes=2 * 1024 * 1024, backupCount=5, encoding="utf-8")
    debug_file.setLevel(logging.DEBUG)
    debug_file.setFormatter(logging.Formatter("%(asctime)s - %(filename)s:%(lineno)d - %(levelname)s - %(message)s"))

    memory = MemoryLogHandler(log_bus)
    memory.setLevel(logging.DEBUG)
    memory.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S"))
    memory.addFilter(NoiseFilter())

    _file_queue = queue.SimpleQueue()
    queued_files = LocalQueueHandler(_file_queue)
    queued_files.setLevel(logging.DEBUG)
    queued_files.addFilter(NoiseFilter())

    _file_listener = QueueListener(
        _file_queue,
        info_file,
        debug_file,
        respect_handler_level=True,
    )
    _file_listener.start()
    atexit.register(_stop_file_listener)

    root.addHandler(console)
    root.addHandler(memory)
    root.addHandler(queued_files)
    return root


def enqueue_file_log(
    name: str,
    level: int,
    message: str,
    args: tuple[object, ...] = (),
    *,
    pathname: str = "",
    lineno: int = 0,
) -> None:
    """直接加入后台文件日志队列，不经过业务线程的 Handler 链。"""

    file_queue = _file_queue
    if file_queue is None:
        return
    file_queue.put(
        logging.LogRecord(
            name=name,
            level=level,
            pathname=pathname,
            lineno=lineno,
            msg=message,
            args=args,
            exc_info=None,
        )
    )


logger = logging.getLogger("robot")


def get_logger(name: str | None = None) -> logging.Logger:
    return logger if not name else logging.getLogger(f"robot.{name}")


def configure(level: str = "INFO") -> logging.Logger:
    global logger
    logger = setup_logging(level)
    for handler in logger.handlers:
        if isinstance(handler, logging.StreamHandler) and not isinstance(handler, RotatingFileHandler):
            if _console_enabled:
                handler.setLevel(getattr(logging, level.upper(), logging.INFO))
            else:
                handler.setLevel(logging.CRITICAL + 1)
    return logger


def set_console_enabled(enabled: bool) -> None:
    global _console_enabled
    _console_enabled = enabled
    for handler in logger.handlers:
        if isinstance(handler, logging.StreamHandler) and not isinstance(handler, RotatingFileHandler):
            handler.setLevel(logging.INFO if enabled else logging.CRITICAL + 1)
