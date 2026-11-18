from __future__ import annotations

from collections.abc import Callable
from typing import Any

from robot_core.foundation.types import Type
from robot_napcat.message_parts.segment_factory import MessageSegmentFactory, MessageSegmentPredicates


class MessageSegmentCleaner:
    """普通 NapCat message segment 清洗器。"""

    def __init__(self, *, clean_node_segment: Callable[[dict[str, Any]], dict[str, Any] | None]) -> None:
        self.clean_node_segment = clean_node_segment

    def clean_segment(self, segment: Any) -> dict[str, Any] | None:
        if not isinstance(segment, dict):
            if segment is None:
                return None
            return MessageSegmentFactory.segment(Type.Msg.text, str(segment))
        if not MessageSegmentPredicates.is_segment(segment):
            return None
        if segment["type"] == Type.Msg.node:
            return self.clean_node_segment(segment)

        data = segment.get("data")
        if not isinstance(data, dict):
            data = {} if data is None else {"value": data}

        kind = segment["type"]
        if kind == Type.Msg.text:
            return self._clean_text(kind, data)
        if kind == Type.Msg.at:
            return self._clean_at(kind, data)
        if kind in {Type.Msg.image, Type.Msg.record, Type.Msg.file, Type.Msg.video}:
            return self._clean_file_like(kind, data)
        if kind == Type.Msg.reply:
            return self._clean_id_like(kind, data, "id")
        if kind == Type.Msg.face:
            return self._clean_id_like(kind, data, "id")
        return {"type": kind, "data": data}

    def _clean_text(self, kind: str, data: dict[str, Any]) -> dict[str, Any] | None:
        text = data.get("text")
        if text is None:
            return None
        return {"type": kind, "data": {"text": str(text)}}

    def _clean_at(self, kind: str, data: dict[str, Any]) -> dict[str, Any] | None:
        qq = data.get("qq")
        if qq is None:
            return None
        return {"type": kind, "data": {"qq": str(qq)}}

    def _clean_file_like(self, kind: str, data: dict[str, Any]) -> dict[str, Any] | None:
        file_value = data.get("file") or data.get("url")
        if not file_value:
            return None
        cleaned = dict(data)
        cleaned["file"] = str(file_value)
        return {"type": kind, "data": cleaned}

    def _clean_id_like(self, kind: str, data: dict[str, Any], key: str) -> dict[str, Any] | None:
        value = data.get(key)
        if value is None:
            return None
        return {"type": kind, "data": {key: str(value)}}
