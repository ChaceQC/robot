from __future__ import annotations

from typing import Any, Protocol


class DetailWidget(Protocol):
    def update(self, content: Any) -> None:
        pass
