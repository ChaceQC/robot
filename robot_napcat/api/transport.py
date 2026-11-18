from __future__ import annotations

from typing import Any, Protocol


class NapCatApiTransportError(ConnectionError):
    """NapCat API 传输已提交但未能正常完成。"""


class NapCatApiTransportUnavailable(NapCatApiTransportError):
    """NapCat API 传输当前不可用，调用方可以安全回退其他传输。"""


class NapCatApiTransport(Protocol):
    @property
    def available(self) -> bool:
        ...

    def request(
        self,
        action: str,
        params: dict[str, Any],
        *,
        timeout: int | float,
    ) -> dict[str, Any]:
        ...
