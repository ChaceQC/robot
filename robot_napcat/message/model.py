from __future__ import annotations

from typing import Any

import msgspec

from robot_core.observability import logger
from robot_napcat.message.display_names import MessageDisplayNameRegistry
from robot_napcat.message.fields import MessageFieldParser, MessageFields
from robot_napcat.message.mentions import mentioned_user_ids
from robot_napcat.message.payload import (
    COMPACT_EVENT_FIELDS,
    NapCatEventPayload,
)
from robot_napcat.message.profile import ProfileLike
from robot_napcat.message_parts.log_formatter import DEFAULT_MESSAGE_LOG_FORMATTER


log = logger.get_logger("message")


class Message:
    """NapCat WebSocket 事件模型。

    只负责解析事件本身，不在解析/格式化阶段主动调用 HTTP API。
    """

    _parser = MessageFieldParser()
    _event_decoder = msgspec.json.Decoder(type=dict[str, Any])

    def __init__(self, msg: dict[str, Any], *, log_raw: bool = True):
        if log_raw:
            log.debug("raw event: %s", msg)
        self._raw_event: dict[str, Any] | None = msg
        self._event_data: dict[str, Any] | None = msg
        self._raw_json: str | None = None
        self._payload: NapCatEventPayload | None = None
        self._raw_at_entries_cache: list[tuple[Any, Any]] | None = None
        self._fields: MessageFields = self._parser.parse(msg)
        self._display_names = MessageDisplayNameRegistry(raw_event=msg, messages=self._fields.messages)
        self._display_names.initialize(user_id=self._fields.user_id, sender_name=self._fields.sender.name)

    @classmethod
    def from_payload(cls, payload: NapCatEventPayload, raw_json: str) -> Message:
        self = cls.__new__(cls)
        self._raw_event = None
        self._event_data = None
        self._raw_json = raw_json
        self._payload = payload
        self._raw_at_entries_cache = None
        self._fields = self._parser.parse_payload(payload)
        self._display_names = MessageDisplayNameRegistry(
            messages=self._fields.messages,
            raw_at_loader=self._load_raw_at_entries,
        )
        self._display_names.initialize(
            user_id=self._fields.user_id,
            sender_name=self._fields.sender.name,
        )
        return self

    @property
    def raw_event(self) -> dict[str, Any]:
        event = self._raw_event
        if event is None:
            raw_json = self._raw_json
            event = self._event_decoder.decode(raw_json) if raw_json else self.event_data
            event["message"] = self._fields.messages
            self._raw_event = event
        return event

    @property
    def event_data(self) -> dict[str, Any]:
        event = self._event_data
        if event is not None:
            return event
        payload = self._payload
        if payload is None:
            return self.raw_event
        event = {
            name: value
            for name in COMPACT_EVENT_FIELDS
            if (value := getattr(payload, name)) is not None
        }
        event["message"] = self._fields.messages
        self._event_data = event
        return event

    def _load_raw_at_entries(self) -> list[tuple[Any, Any]]:
        cached = self._raw_at_entries_cache
        if cached is not None:
            return cached
        payload = self._payload
        cached = []
        if payload is not None and payload.raw is not None:
            for element in payload.raw.elements or ():
                text_element = element.textElement
                if text_element is not None:
                    cached.append((text_element.atUid, text_element.content))
        self._raw_at_entries_cache = cached
        return cached

    def set_display_names(
        self,
        *,
        group_name: str | None = None,
        user_name: str | None = None,
        operator_name: str | None = None,
        target_name: str | None = None,
        names: dict[str, str] | None = None,
    ) -> None:
        """注入由 Bot 层 HTTP 查询到的群名/用户名。

        Message 本身只解析 NapCat 推送事件，不主动发 HTTP 请求；需要补齐
        notice/request 中缺失的昵称时由 Bot 调用本方法写入展示名。
        """

        clean_group_name = self._display_names.inject(
            user_id=self._fields.user_id,
            operator_id=self._fields.operator_id,
            target_id=self._fields.target_id,
            group_name=group_name,
            user_name=user_name,
            operator_name=operator_name,
            target_name=target_name,
            names=names,
        )
        if clean_group_name:
            self._fields.group_name = clean_group_name
            if self._event_data is not None:
                self._event_data["group_name"] = clean_group_name

    def _display_person(self, user_id: str | None, *, system_zero: bool = False) -> str:
        return self._display_names.display_person(user_id, system_zero=system_zero)

    def display_person(self, user_id: str | None, *, system_zero: bool = False) -> str:
        return self._display_person(user_id, system_zero=system_zero)

    def known_display_name(self, user_id: str | None) -> str | None:
        """返回事件本身已经携带的昵称，不触发外部查询。"""

        return self._display_names.known_name(user_id)

    def formated(self) -> str:
        return self.__formated(is_complete=False)

    def formated_all(self) -> str:
        return self.__formated(is_complete=True)

    def __formated(self, is_complete: bool = False) -> str:
        return DEFAULT_MESSAGE_LOG_FORMATTER.format(self, complete=is_complete)

    def format_segments(self, complete: bool = False) -> str:
        return DEFAULT_MESSAGE_LOG_FORMATTER.format_segments(self, complete=complete)

    @property
    def self_id(self) -> str:
        return self._fields.self_id

    @property
    def post_type(self) -> str:
        return self._fields.post_type

    @property
    def notice_type(self) -> str | None:
        return self._fields.notice_type

    @property
    def sub_type(self) -> str | None:
        return self._fields.sub_type

    @property
    def request_type(self) -> str | None:
        return self._fields.request_type

    @property
    def user_id(self) -> str | None:
        return self._fields.user_id

    @property
    def group_id(self) -> str | None:
        return self._fields.group_id

    @property
    def group_name(self) -> str | None:
        return self._fields.group_name

    @property
    def group_display_name(self) -> str:
        if self._fields.group_name and self._fields.group_id and self._fields.group_name != self._fields.group_id:
            return f"{self._fields.group_name}（{self._fields.group_id}）"
        return self._fields.group_name or self._fields.group_id or "unknown"

    @property
    def time(self) -> int | None:
        return self._fields.time

    @property
    def message_id(self) -> str | None:
        return self._fields.message_id

    @property
    def message_type(self) -> str | None:
        return self._fields.message_type

    @property
    def sender_nickname(self) -> str | None:
        return self._fields.sender.nickname

    @property
    def sender_card(self) -> str | None:
        return self._fields.sender.card

    @property
    def sender_name(self) -> str:
        return self._fields.sender.name

    @property
    def user_display_name(self) -> str:
        return self._display_person(self._fields.user_id)

    @property
    def operator_display_name(self) -> str:
        return self._display_person(self._fields.operator_id, system_zero=True)

    @property
    def target_display_name(self) -> str:
        return self._display_person(self._fields.target_id)

    @property
    def sender_role(self) -> str | None:
        return self._fields.sender.role

    @property
    def messages(self) -> list[dict[str, Any]]:
        return self._fields.messages

    @property
    def mentioned_user_ids(self) -> list[str]:
        return mentioned_user_ids(self._fields.messages)

    @property
    def message_len(self) -> int:
        return self._fields.message_len

    @property
    def raw_message(self) -> str:
        return self._fields.raw_message

    @property
    def is_message(self) -> bool:
        return self._fields.is_message

    @property
    def is_recv(self) -> bool:
        return self._fields.is_recv

    @property
    def is_group(self) -> bool:
        return self._fields.is_group

    @property
    def target_id(self) -> str | None:
        return self._fields.target_id

    @property
    def operator_id(self) -> str | None:
        return self._fields.operator_id

    @property
    def profile_like(self) -> ProfileLike | None:
        return self._fields.profile_like

    @property
    def file_info(self) -> dict[str, Any]:
        return self._fields.file_info

    @property
    def comment(self) -> str | None:
        return self._fields.comment

    @property
    def flag(self) -> str | None:
        return self._fields.flag

    @property
    def online(self) -> bool:
        return self._fields.online

    def __str__(self) -> str:
        return self.formated()
