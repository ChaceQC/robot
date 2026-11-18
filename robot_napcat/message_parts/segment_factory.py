from __future__ import annotations

from typing import Any, Iterable

from robot_core.foundation.types import Type


class MessageSegmentFactory:
    """普通 NapCat message segment 构造器。"""

    @staticmethod
    def segment(kind: str, data: Any) -> dict[str, Any]:
        if isinstance(data, dict):
            return {"type": kind, "data": data}
        if kind == Type.Msg.text:
            return {"type": Type.Msg.text, "data": {"text": str(data)}}
        if kind == Type.Msg.at:
            return {"type": Type.Msg.at, "data": {"qq": str(data)}}
        if kind in {Type.Msg.image, Type.Msg.record, Type.Msg.file, Type.Msg.video}:
            return {"type": kind, "data": {"file": str(data)}}
        if kind == Type.Msg.reply:
            return {"type": Type.Msg.reply, "data": {"id": str(data)}}
        if kind == Type.Msg.face:
            return {"type": Type.Msg.face, "data": {"id": str(data)}}
        if kind == Type.Msg.music:
            return {"type": Type.Msg.music, "data": data}
        if kind == Type.Msg.node:
            return {"type": Type.Msg.node, "data": data}
        return {"type": kind, "data": data if isinstance(data, dict) else {"value": data}}

    @classmethod
    def build(cls, messages: Iterable[tuple[str, Any] | dict[str, Any]]) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for item in messages:
            if isinstance(item, dict):
                result.append(item)
                continue
            kind, data = item
            result.append(cls.segment(kind, data))
        return result


class MessageSegmentPredicates:
    """NapCat message segment 类型判断。"""

    @staticmethod
    def is_segment(item: Any, kind: str | None = None) -> bool:
        if not isinstance(item, dict) or not isinstance(item.get("type"), str):
            return False
        if "data" not in item:
            return False
        return kind is None or item.get("type") == kind

    @classmethod
    def is_at_segment(cls, item: Any) -> bool:
        return cls.is_segment(item, Type.Msg.at) and isinstance(item.get("data"), dict) and "qq" in item["data"]

    @classmethod
    def is_forward_messages(cls, messages: list[dict[str, Any]]) -> bool:
        return bool(messages) and all(cls.is_segment(item, Type.Msg.node) for item in messages)
