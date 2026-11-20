from __future__ import annotations

from typing import Any, Protocol

from robot_core.foundation.types import Type
from robot_core.observability import logger
from robot_napcat.api.client import Api
from robot_napcat.message import Message
from robot_napcat.message.normalizer import MessageValueNormalizer
from robot_napcat.message_parts.reply_resolution import (
    REPLY_RESOLUTION_ERROR_KEY,
    RESOLVED_REPLY_MESSAGE_KEY,
)
from robot_napcat.reply_parts.lookup_services import GET_MSG_CACHE_TTL_SECONDS


log = logger.get_logger("message_service")


class ReplyMessageLookupPort(Protocol):
    """回复消息查询端口，由同一个 Reply 实例提供以复用 NapCat 查询缓存。"""

    def get_msg(self, message_id: str) -> dict[str, Any]: ...


class MessageReplyResolver:
    """复用 Reply 的消息缓存，按需读取当前会话内的直接引用。"""

    def __init__(self, lookup: ReplyMessageLookupPort) -> None:
        self.lookup = lookup

    def remember(self, msg: Message) -> None:
        if not msg.is_message or not msg.message_id:
            return
        cache = getattr(self.lookup, "cache", None)
        if cache is not None:
            cache.set((Api.get_msg, msg.message_id), msg.event_data, ttl=GET_MSG_CACHE_TTL_SECONDS)

    def resolve(self, msg: Message, reply_data: dict[str, Any]) -> tuple[dict[str, Any] | None, bool]:
        """返回引用内容，以及查询是否抛出异常。"""
        event = reply_data.get(RESOLVED_REPLY_MESSAGE_KEY)
        prefilled = isinstance(event, dict)
        if not prefilled:
            if reply_data.get(REPLY_RESOLUTION_ERROR_KEY):
                return None, True
            message_id = MessageValueNormalizer.as_str(reply_data.get("id")).strip()
            if not message_id:
                return None, False
            try:
                event = self.lookup.get_msg(message_id)
            except Exception as exc:
                log.debug("查询回复消息失败 message_id=%s error=%s", message_id, exc)
                return None, True
            if not isinstance(event, dict) or not event:
                return None, False

        if not self._same_conversation(msg, event):
            return None, False
        if prefilled:
            return event, False
        return self._normalize_reply_event(event, parent_event=msg.event_data), False

    @staticmethod
    def _same_conversation(msg: Message, event: dict[str, Any]) -> bool:
        message_type = Type.MsgAttr.group if msg.is_group else Type.MsgAttr.private
        reply_type = event.get("message_type")
        if reply_type and reply_type != message_type:
            return False
        group_id = MessageValueNormalizer.as_str(event.get("group_id"))
        if group_id not in {"", "0", msg.group_id}:
            return False
        if msg.is_group:
            return True

        peer_id = msg.target_id if msg.user_id == msg.self_id else msg.user_id
        if not peer_id or peer_id == "0":
            return True
        sender = event.get("sender")
        sender_id = event.get("user_id") or (sender.get("user_id") if isinstance(sender, dict) else None)
        participants = {msg.self_id, peer_id, "", "0"}
        return all(
            MessageValueNormalizer.as_str(value) in participants
            for value in (sender_id, event.get("target_id"))
        )

    @staticmethod
    def _normalize_reply_event(
        raw_reply: dict[str, Any],
        *,
        parent_event: dict[str, Any],
    ) -> dict[str, Any]:
        event = dict(raw_reply)
        event.setdefault("post_type", Type.Post.notice if "notice_type" in event else "message")
        event.setdefault("message_type", parent_event.get("message_type"))
        event.setdefault("group_id", parent_event.get("group_id"))
        event.setdefault("group_name", parent_event.get("group_name"))
        event.setdefault("self_id", parent_event.get("self_id"))
        sender = event.get("sender") if isinstance(event.get("sender"), dict) else {}
        event.setdefault("user_id", sender.get("user_id") or parent_event.get("user_id"))
        event["message"] = MessageValueNormalizer.normalize_messages(event.get("message"))
        return event
