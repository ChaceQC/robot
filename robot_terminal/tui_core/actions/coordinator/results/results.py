from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


TuiRefreshTarget = Literal["none", "table", "logs"]


@dataclass(frozen=True, slots=True)
class TuiActionResult:
    refresh: TuiRefreshTarget = "none"

    @classmethod
    def none(cls) -> "TuiActionResult":
        return cls(refresh="none")

    @classmethod
    def table(cls) -> "TuiActionResult":
        return cls(refresh="table")

    @classmethod
    def logs(cls) -> "TuiActionResult":
        return cls(refresh="logs")
