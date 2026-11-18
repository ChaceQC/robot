from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TuiNavigationState:
    mode: str
    table_name: str
    log_channel: str
