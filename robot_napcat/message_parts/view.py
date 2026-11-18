from __future__ import annotations

from typing import Any, Protocol


class MessageView(Protocol):
    """日志格式化只依赖的 Message 只读视图。"""

    raw_event: dict[str, Any]

    @property
    def is_message(self) -> bool: ...

    @property
    def is_recv(self) -> bool: ...

    @property
    def is_group(self) -> bool: ...

    @property
    def post_type(self) -> str: ...

    @property
    def notice_type(self) -> str | None: ...

    @property
    def sub_type(self) -> str | None: ...

    @property
    def request_type(self) -> str | None: ...

    @property
    def group_id(self) -> str | None: ...

    @property
    def group_name(self) -> str | None: ...

    @property
    def group_display_name(self) -> str: ...

    @property
    def user_id(self) -> str | None: ...

    @property
    def user_display_name(self) -> str: ...

    @property
    def operator_id(self) -> str | None: ...

    @property
    def operator_display_name(self) -> str: ...

    @property
    def target_id(self) -> str | None: ...

    @property
    def target_display_name(self) -> str: ...

    @property
    def message_id(self) -> str | None: ...

    @property
    def sender_name(self) -> str: ...

    @property
    def messages(self) -> list[dict[str, Any]]: ...

    @property
    def profile_like(self) -> Any | None: ...

    @property
    def file_info(self) -> dict[str, Any]: ...

    @property
    def comment(self) -> str | None: ...

    @property
    def online(self) -> bool: ...

    def display_person(self, user_id: str | None, *, system_zero: bool = False) -> str: ...
