from __future__ import annotations

from typing import Any

from robot_core.foundation.types import Type
from robot_napcat.message_parts.emoji import face_name
from robot_napcat.message_parts.reply_resolution import (
    REPLY_RESOLUTION_ERROR_KEY,
    RESOLVED_REPLY_FORMAT_CACHE_KEY,
    RESOLVED_REPLY_MESSAGE_KEY,
)
from robot_napcat.message_parts.view import MessageView


class SegmentFormatter:
    """消息段格式化策略。"""

    def format(self, msg: MessageView, *, complete: bool = False) -> str:
        chunks: list[str] = []
        for item in msg.messages:
            kind = item.get("type")
            data = item.get("data") if isinstance(item.get("data"), dict) else {}
            chunks.append(self._format_one(msg, kind, data, complete=complete))
        return " ".join(chunk for chunk in chunks if chunk).strip()

    def _format_one(self, msg: MessageView, kind: Any, data: dict[str, Any], *, complete: bool) -> str:
        if kind == Type.Msg.text:
            text = str(data.get("text", "")).replace("\n", " ")
            return text if complete or len(text) <= 50 else text[:50] + "..."
        if kind == Type.Msg.at:
            qq = str(data.get("qq", ""))
            return "[@全体成员]" if qq == "all" else f"[@{msg.display_person(qq)}]"
        if kind == Type.Msg.image:
            summary = data.get("summary")
            return str(summary) if summary else "[图片]"
        if kind == Type.Msg.face:
            raw = data.get("raw") if isinstance(data.get("raw"), dict) else {}
            face_id = data.get("id", "")
            face_text = raw.get("faceText") or face_name(face_id) or face_id
            return f"[表情 {face_text}]"
        if kind == Type.Msg.reply:
            return self._format_reply(data, complete=complete)
        if kind == Type.Msg.json:
            return "[JSON消息]"
        if kind == Type.Msg.xml:
            return "[XML消息]"
        if kind == Type.Msg.file:
            return "[文件]"
        if kind == Type.Msg.record:
            return "[语音]"
        if kind == Type.Msg.forward:
            return "[合并转发]"
        if kind == Type.Msg.poke:
            return "[戳一戳]"
        if kind == Type.Msg.video:
            return "[视频]"
        return f"[{kind or '其他消息'}]"

    def _format_reply(self, data: dict[str, Any], *, complete: bool) -> str:
        message_id = str(data.get("id", "")).strip()
        resolved = data.get(RESOLVED_REPLY_MESSAGE_KEY)
        if isinstance(resolved, dict) and resolved:
            cache_key = "complete" if complete else "short"
            cached = self._get_cached_reply_format(data, cache_key)
            if cached is not None:
                return cached
            try:
                from robot_napcat.message import Message

                reply_msg = Message(resolved, log_raw=False)
                name = reply_msg.user_display_name
                body = self.format(reply_msg, complete=complete)
                result = f"[回复 （[{name}]：{body}）]" if body else f"[回复 （[{name}]）]"
                self._set_cached_reply_format(data, cache_key, result)
                return result
            except Exception:
                pass

        error = data.get(REPLY_RESOLUTION_ERROR_KEY)
        if error:
            return f"[回复 {message_id or '未知'} 获取失败]"
        return f"[回复 {message_id}]"

    @staticmethod
    def _get_cached_reply_format(data: dict[str, Any], cache_key: str) -> str | None:
        cache = data.get(RESOLVED_REPLY_FORMAT_CACHE_KEY)
        if isinstance(cache, dict):
            value = cache.get(cache_key)
            if isinstance(value, str):
                return value
        return None

    @staticmethod
    def _set_cached_reply_format(data: dict[str, Any], cache_key: str, value: str) -> None:
        cache = data.get(RESOLVED_REPLY_FORMAT_CACHE_KEY)
        if not isinstance(cache, dict):
            cache = {}
            data[RESOLVED_REPLY_FORMAT_CACHE_KEY] = cache
        cache[cache_key] = value
