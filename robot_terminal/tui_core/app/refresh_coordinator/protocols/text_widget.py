from __future__ import annotations

from typing import Any, Protocol


class RefreshTextWidget(Protocol):
    def update(self, content: Any) -> None:
        pass
