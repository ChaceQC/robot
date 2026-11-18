from __future__ import annotations

from collections.abc import Callable
from typing import Any

from robot_core.foundation.types import Type
from robot_napcat.message.normalizer import MessageValueNormalizer


class MessageDisplayNameRegistry:
    """消息展示名注册表。"""

    def __init__(
        self,
        *,
        messages: list[dict[str, Any]],
        raw_event: dict[str, Any] | None = None,
        raw_loader: Callable[[], dict[str, Any]] | None = None,
        raw_at_loader: Callable[[], list[tuple[Any, Any]]] | None = None,
    ) -> None:
        self.raw_event = raw_event or {}
        self.raw_loader = raw_loader
        self.raw_at_loader = raw_at_loader
        self.messages = messages
        self._names: dict[str, str] = {}

    def initialize(self, *, user_id: str | None, sender_name: str) -> None:
        self.remember(user_id, sender_name)
        self.remember_at_display_names()

    def remember(self, user_id: str | None, name: Any) -> None:
        if not user_id or user_id == "0":
            return
        clean_name = MessageValueNormalizer.clean_display_name(name)
        if clean_name and clean_name not in {user_id, "unknown"}:
            self._names[user_id] = clean_name

    def remember_at_display_names(self) -> None:
        has_at_segment = False
        for item in self.messages:
            if not isinstance(item, dict):
                continue
            if item.get("type") != Type.Msg.at:
                continue
            has_at_segment = True
            data = item.get("data") if isinstance(item.get("data"), dict) else {}
            qq = MessageValueNormalizer.as_str_or_none(data.get("qq"))
            name = data.get("name") or data.get("nickname") or data.get("text")
            self.remember(qq, MessageValueNormalizer.clean_at_name(name))

        if not has_at_segment:
            return
        if self.raw_at_loader is not None:
            for at_uid_value, content in self.raw_at_loader():
                self._remember_raw_at(at_uid_value, content)
            return
        raw = self._load_raw()
        self.remember_at_display_names_from_raw(raw)

    def _load_raw(self) -> dict[str, Any]:
        if self.raw_loader is not None:
            return self.raw_loader()
        raw = self.raw_event.get("raw")
        return raw if isinstance(raw, dict) else {}

    def remember_at_display_names_from_raw(self, raw: dict[str, Any]) -> None:
        elements = raw.get("elements") if isinstance(raw.get("elements"), list) else []
        for element in elements:
            if not isinstance(element, dict):
                continue
            text_element = element.get("textElement")
            if not isinstance(text_element, dict):
                continue
            at_uid = MessageValueNormalizer.as_str_or_none(text_element.get("atUid"))
            if not at_uid or at_uid == "0":
                continue
            self._remember_raw_at(at_uid, text_element.get("content"))

    def _remember_raw_at(self, at_uid_value: Any, content: Any) -> None:
        at_uid = MessageValueNormalizer.as_str_or_none(at_uid_value)
        if not at_uid or at_uid == "0":
            return
        clean_name = MessageValueNormalizer.clean_at_name(content)
        self.remember(at_uid, clean_name)
        if not clean_name:
            return
        for item in self.messages:
            if not isinstance(item, dict) or item.get("type") != Type.Msg.at:
                continue
            data = item.get("data")
            if not isinstance(data, dict):
                continue
            if MessageValueNormalizer.as_str_or_none(data.get("qq")) == at_uid:
                data.setdefault("name", clean_name)

    def inject(
        self,
        *,
        user_id: str | None,
        operator_id: str | None,
        target_id: str | None,
        group_name: str | None = None,
        user_name: str | None = None,
        operator_name: str | None = None,
        target_name: str | None = None,
        names: dict[str, str] | None = None,
    ) -> str | None:
        self.remember(user_id, user_name)
        self.remember(operator_id, operator_name)
        self.remember(target_id, target_name)
        if names:
            for name_user_id, name in names.items():
                self.remember(str(name_user_id), name)
        return MessageValueNormalizer.clean_display_name(group_name)

    def display_person(self, user_id: str | None, *, system_zero: bool = False) -> str:
        if not user_id:
            return "unknown"
        if user_id == "0":
            return "系统（0）" if system_zero else "0"
        name = self._names.get(user_id)
        if name and name != user_id:
            return f"{name}（{user_id}）"
        return user_id

    def known_name(self, user_id: str | None) -> str | None:
        if not user_id or user_id == "0":
            return None
        return self._names.get(str(user_id))
