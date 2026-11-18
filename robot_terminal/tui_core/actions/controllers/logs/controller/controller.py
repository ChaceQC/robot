from __future__ import annotations

from typing import Any


class LogActionController:
    """日志 TUI 动作控制器。"""

    def __init__(self, log_bus: Any) -> None:
        self.log_bus = log_bus

    def clear(self, channel: str) -> None:
        self.log_bus.clear(channel)
