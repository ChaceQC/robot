from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class TuiActionContext:
    """TUI action 执行上下文。"""

    mode: str
    table_name: str
    log_channel: str
    row: dict[str, Any] | None
    row_index: int | None
