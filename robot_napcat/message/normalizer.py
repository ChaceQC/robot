from __future__ import annotations

from typing import Any

from robot_core.foundation.types import Type


class MessageValueNormalizer:
    @staticmethod
    def as_str(value: Any) -> str:
        return "" if value is None else str(value)

    @staticmethod
    def as_str_or_none(value: Any) -> str | None:
        return None if value is None else str(value)

    @staticmethod
    def normalize_messages(value: Any) -> list[dict[str, Any]]:
        if value is None:
            return []
        if isinstance(value, list):
            return value
        if isinstance(value, str):
            return [{"type": Type.Msg.text, "data": {"text": value}}]
        if isinstance(value, dict):
            return [value]
        return [{"type": Type.Msg.text, "data": {"text": str(value)}}]

    @staticmethod
    def to_text(messages: list[dict[str, Any]]) -> str:
        parts: list[str] = []
        for item in messages:
            if item.get("type") == Type.Msg.text:
                parts.append(str(item.get("data", {}).get("text", "")))
        return "".join(parts)

    @staticmethod
    def clean_display_name(value: Any) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    @classmethod
    def clean_at_name(cls, value: Any) -> str | None:
        text = cls.clean_display_name(value)
        if not text:
            return None
        return (
            text.lstrip("@＠")
            .replace("\u2066", "")
            .replace("\u2067", "")
            .replace("\u2068", "")
            .replace("\u2069", "")
            .strip()
            or None
        )
