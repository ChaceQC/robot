from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from robot_terminal.tui_core.navigation.state import TuiNavigationState


TuiNavigationRefreshTarget = Literal["current", "table", "logs"]


@dataclass(frozen=True, slots=True)
class TuiNavigationActionResult:
    state: TuiNavigationState
    refresh: TuiNavigationRefreshTarget
