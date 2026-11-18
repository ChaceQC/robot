from __future__ import annotations

from typing import Any


class ConfigValueConverters:
    """ConfigStore 类型转换策略。"""

    @staticmethod
    def to_int(value: Any, fallback: int) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return fallback

    @staticmethod
    def to_bool(value: Any, fallback: bool) -> bool:
        if isinstance(value, bool):
            return value
        if value is None:
            return fallback
        return str(value).strip().lower() in {"1", "true", "yes", "on", "y"}
