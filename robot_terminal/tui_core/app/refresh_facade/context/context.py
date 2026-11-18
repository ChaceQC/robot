from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class TuiAppRefreshContext:
    """TUI App 刷新上下文。"""

    services: Any
    mode_getter: Callable[[], str]
    mode_setter: Callable[[str], None]
    table_name_getter: Callable[[], str]
    log_channel_getter: Callable[[], str]
    rows_getter: Callable[[], list[dict[str, Any]]]
    table_limit: int = 500
