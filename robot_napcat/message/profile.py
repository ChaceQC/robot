from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class ProfileLike:
    operator_nick: str = ""
    times: int = 0
