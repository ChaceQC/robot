from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


TuiDetailScrollDirection = Literal["page_up", "page_down"]


@dataclass(frozen=True, slots=True)
class TuiDetailScrollCommand:
    """TUI 详情面板滚动命令。"""

    direction: TuiDetailScrollDirection
    animate: bool = False
