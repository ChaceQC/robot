from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class LogRefreshSnapshot:
    """一次日志刷新得到的展示快照。"""

    rows: list[dict[str, Any]]
    event_ids: list[int]
