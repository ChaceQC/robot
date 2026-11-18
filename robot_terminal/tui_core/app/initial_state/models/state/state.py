from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TuiInitialState:
    """TUI 初始导航状态。"""

    mode: str
    table_name: str
    log_channel: str
