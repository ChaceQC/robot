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


log = logger.get_logger("message_service")


class ReplyMessageLookupPort(Protocol):
    """回复消息查询端口，由同一个 Reply 实例提供以复用 NapCat 查询缓存。"""

    def get_msg(self, message_id: str) -> dict[str, Any]: ...


class MessageReplyResolver:
    """递归补齐 reply 段引用的原消息。

    `Reply.get_msg()` 底层已有 TTL 缓存；这里只负责在一条事件内递归解析并把结果
    写回 reply segment，避免日志格式化阶段再创建新的 Reply/HTTP 客户端。
    """

    def __init__(self, lookup: ReplyMessageLookupPort, *, max_depth: int = 5) -> None:
        self.lookup = lookup
        self.max_depth = max_depth

    def enrich(self, msg: Message) -> None:
        if not msg.is_message:
            return
        event = msg.event_data
        self._cache_event(msg.message_id, event)
        self._resolve_segments(
            msg.messages,
            parent_event=event,
            depth=0,
            seen=set(),
        )

    def _resolve_segments(
        self,
        segments: list[dict[str, Any]],
        *,
        parent_event: dict[str, Any],
        depth: int,
        seen: set[str],
    ) -> None:
        if depth >= self.max_depth:
            return
        for segment in segments:
            if segment.get("type") != Type.Msg.reply:
                continue
            data = segment.get("data")
            if not isinstance(data, dict):
                continue
            self._resolve_one(data, parent_event=parent_event, depth=depth, seen=seen)

    def _resolve_one(
        self,
        data: dict[str, Any],
        *,
        parent_event: dict[str, Any],
        depth: int,
        seen: set[str],
    ) -> None:
        message_id = MessageValueNormalizer.as_str(data.get("id")).strip()
        if not message_id:
            return
        if message_id in seen:
            data[REPLY_RESOLUTION_ERROR_KEY] = "递归引用"
            return

        try:
            raw_reply = self.lookup.get_msg(message_id)
        except Exception as exc:
            data[REPLY_RESOLUTION_ERROR_KEY] = str(exc)
            log.debug("查询回复消息失败 message_id=%s error=%s", message_id, exc)
            return
        if not isinstance(raw_reply, dict) or not raw_reply:
            return

        reply_event = self._normalize_reply_event(raw_reply, parent_event=parent_event)
        self._cache_event(message_id, reply_event)
        data[RESOLVED_REPLY_MESSAGE_KEY] = reply_event
        self._resolve_segments(
            MessageValueNormalizer.normalize_messages(reply_event.get("message")),
            parent_event=reply_event,
            depth=depth + 1,
            seen={*seen, message_id},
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

    def _cache_event(self, message_id: str | None, event: dict[str, Any]) -> None:
        if not message_id:
            return
        cache = getattr(self.lookup, "cache", None)
        setter = getattr(cache, "set", None)
        if not callable(setter):
            return
        try:
            setter((Api.get_msg, str(message_id)), event, ttl=3600)
        except Exception as exc:
            log.debug("缓存消息失败 message_id=%s error=%s", message_id, exc)
