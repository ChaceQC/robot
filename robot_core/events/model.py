from __future__ import annotations

from typing import Any, Protocol


class Event(Protocol):
    """适配器归一化后的事件字段，由现有 Message 直接提供。"""

    @property
    def post_type(self) -> str: ...

    @property
    def notice_type(self) -> str | None: ...

    @property
    def sub_type(self) -> str | None: ...

    @property
    def request_type(self) -> str | None: ...

    @property
    def message_type(self) -> str | None: ...

    @property
    def group_id(self) -> str | None: ...

    @property
    def user_id(self) -> str | None: ...

    @property
    def self_id(self) -> str: ...

    @property
    def message_id(self) -> str | None: ...

    @property
    def messages(self) -> list[dict[str, Any]]: ...

    @property
    def raw_message(self) -> str: ...

    @property
    def is_message(self) -> bool: ...

    @property
    def online(self) -> bool: ...
