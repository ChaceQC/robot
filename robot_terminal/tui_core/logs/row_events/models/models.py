from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


TuiRowEventRefreshTarget = Literal["none", "logs"]


@dataclass(frozen=True, slots=True)
class TuiRowEventResult:
    """TUI 行事件处理结果。"""

    detail_index: int | None = None
    refresh: TuiRowEventRefreshTarget = "none"
