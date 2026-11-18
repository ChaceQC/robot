from __future__ import annotations

from typing import Any


class LogEventsReader:
    """日志事件读取器。"""

    def __init__(self, *, log_bus: Any) -> None:
        self.log_bus = log_bus

    def tail(self, *, log_channel: str, log_limit: int) -> list[dict[str, Any]]:
        return self.log_bus.tail(log_channel, log_limit)
