from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from robot_core.foundation.types import Type
from robot_napcat.message.normalizer import MessageValueNormalizer
from robot_napcat.message.payload import NapCatEventPayload
from robot_napcat.message.profile import ProfileLike


@dataclass(slots=True)
class SenderFields:
    nickname: str | None
    card: str | None
    name: str
    role: str | None


@dataclass(slots=True)
class MessageFields:
    self_id: str
    post_type: str
    notice_type: str | None
    sub_type: str | None
    request_type: str | None
    user_id: str | None
    group_id: str | None
    group_name: str | None
    time: int | None
    message_id: str | None
    message_type: str | None
    sender: SenderFields
    messages: list[dict[str, Any]]
    message_len: int
    raw_message: str
    target_id: str | None
    operator_id: str | None
    comment: str | None
    flag: str | None
    online: bool
    is_message: bool
    is_recv: bool
    is_group: bool
    profile_like: ProfileLike | None
    file_info: dict[str, Any]


class MessageFieldParser:
    """NapCat raw event 字段解析器。"""

    def parse(self, event: dict[str, Any]) -> MessageFields:
        user_id = MessageValueNormalizer.as_str_or_none(event.get("user_id"))
        sender = self._parse_sender(event, user_id)
        messages = MessageValueNormalizer.normalize_messages(event.get("message"))
        post_type = event.get("post_type", "")
        sub_type = event.get("sub_type")
        message_type = event.get("message_type")
        is_message = post_type in Type.Post.message

        return MessageFields(
            self_id=MessageValueNormalizer.as_str(event.get("self_id")),
            post_type=post_type,
            notice_type=event.get("notice_type"),
            sub_type=sub_type,
            request_type=event.get("request_type"),
            user_id=user_id,
            group_id=MessageValueNormalizer.as_str_or_none(event.get("group_id")),
            group_name=MessageValueNormalizer.as_str_or_none(event.get("group_name")),
            time=event.get("time"),
            message_id=MessageValueNormalizer.as_str_or_none(event.get("message_id")),
            message_type=message_type,
            sender=sender,
            messages=messages,
            message_len=len(messages),
            raw_message=event.get("raw_message") or MessageValueNormalizer.to_text(messages),
            target_id=MessageValueNormalizer.as_str_or_none(event.get("target_id")),
            operator_id=MessageValueNormalizer.as_str_or_none(event.get("operator_id")),
            comment=event.get("comment"),
            flag=event.get("flag"),
            online=self._parse_online(event, post_type),
            is_message=is_message,
            is_recv=is_message and Type.Post.message.get(post_type, False),
            is_group=message_type == Type.MsgAttr.group,
            profile_like=self._parse_profile_like(event, sub_type),
            file_info=event.get("file") if isinstance(event.get("file"), dict) else {},
        )

    def parse_payload(self, event: NapCatEventPayload) -> MessageFields:
        user_id = MessageValueNormalizer.as_str_or_none(event.user_id)
        sender_data = event.sender if isinstance(event.sender, dict) else {}
        sender = self._parse_sender_data(sender_data, user_id)
        messages = MessageValueNormalizer.normalize_messages(event.message)
        post_type = event.post_type or ""
        sub_type = event.sub_type
        message_type = event.message_type
        is_message = post_type in Type.Post.message
        status = event.status if isinstance(event.status, dict) else {}

        return MessageFields(
            self_id=MessageValueNormalizer.as_str(event.self_id),
            post_type=post_type,
            notice_type=event.notice_type,
            sub_type=sub_type,
            request_type=event.request_type,
            user_id=user_id,
            group_id=MessageValueNormalizer.as_str_or_none(event.group_id),
            group_name=MessageValueNormalizer.as_str_or_none(event.group_name),
            time=event.time,
            message_id=MessageValueNormalizer.as_str_or_none(event.message_id),
            message_type=message_type,
            sender=sender,
            messages=messages,
            message_len=len(messages),
            raw_message=event.raw_message or MessageValueNormalizer.to_text(messages),
            target_id=MessageValueNormalizer.as_str_or_none(event.target_id),
            operator_id=MessageValueNormalizer.as_str_or_none(event.operator_id),
            comment=event.comment,
            flag=event.flag,
            online=not (post_type == Type.Post.meta_event and status.get("online") is False),
            is_message=is_message,
            is_recv=is_message and Type.Post.message.get(post_type, False),
            is_group=message_type == Type.MsgAttr.group,
            profile_like=self._parse_profile_like_values(
                sub_type,
                operator_nick=event.operator_nick,
                times=event.times,
            ),
            file_info=event.file if isinstance(event.file, dict) else {},
        )

    def _parse_sender(self, event: dict[str, Any], user_id: str | None) -> SenderFields:
        sender = event.get("sender") if isinstance(event.get("sender"), dict) else {}
        return self._parse_sender_data(sender, user_id)

    @staticmethod
    def _parse_sender_data(sender: dict[str, Any], user_id: str | None) -> SenderFields:
        nickname = sender.get("nickname")
        card = sender.get("card")
        return SenderFields(
            nickname=nickname,
            card=card,
            name=card or nickname or user_id or "unknown",
            role=sender.get("role"),
        )

    def _parse_online(self, event: dict[str, Any], post_type: str) -> bool:
        status = event.get("status") if isinstance(event.get("status"), dict) else {}
        return not (post_type == Type.Post.meta_event and status.get("online") is False)

    def _parse_profile_like(self, event: dict[str, Any], sub_type: str | None) -> ProfileLike | None:
        return self._parse_profile_like_values(
            sub_type,
            operator_nick=event.get("operator_nick", ""),
            times=event.get("times", 0),
        )

    @staticmethod
    def _parse_profile_like_values(
        sub_type: str | None,
        *,
        operator_nick: Any,
        times: Any,
    ) -> ProfileLike | None:
        if sub_type != Type.Notice.Notify.profile_like:
            return None
        return ProfileLike(
            operator_nick=operator_nick or "",
            times=int(times or 0),
        )
