from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any


SETTINGS_NAMESPACE = "ai_talk_settings"
PROVIDERS = ("ds", "luna")
GROUP_FIELDS = {
    "prefix_enabled", "mention_enabled", "reply_enabled",
    "reply_others_enabled", "default_provider",
}
_BOOL_FIELDS = (GROUP_FIELDS - {"default_provider"}) | {"image_generation_enabled"}
# 历史配置中的本地 token 限制不再生效，合并保存旧设置时直接忽略。
_RETIRED_FIELDS = {"context_budget_tokens", "context_output_reserve_tokens"}
_LIMITS = {
    "max_images": (1, 16),
    "max_image_bytes": (1024, 25 * 1024 * 1024),
    "max_image_pixels": (1, 64_000_000),
    "image_decode_seconds": (0.1, 30.0),
    "image_retention_days": (1, 365),
    "record_retention_days": (1, 365),
    "max_quote_chars": (100, 32000),
    "max_text_chars": (100, 64000),
    "max_parts": (1, 512),
    "max_quotes": (1, 8),
    "max_active_requests": (1, 32),
    "context_image_tokens": (256, 32768),
    "max_model_calls": (2, 30),
    "max_tool_calls": (1, 64),
    "max_tool_repeats": (1, 4),
    "max_tool_attempts": (1, 3),
    "max_tool_result_chars": (1024, 16000),
    "max_run_seconds": (1.0, 900.0),
    "final_response_reserve_seconds": (0.1, 120.0),
    "delivery_timeout_seconds": (1.0, 30.0),
    "max_active_image_generations": (1, 8),
    "image_generation_timeout_seconds": (1.0, 300.0),
}


@dataclass(frozen=True, slots=True)
class TalkSettings:
    prefix_enabled: bool = True
    mention_enabled: bool = False
    reply_enabled: bool = False
    reply_others_enabled: bool = False
    default_provider: str = "ds"
    # 由管理员确认对应上游能力后启用，不根据模型名称推断。
    image_input_providers: tuple[str, ...] = ()
    max_images: int = 4
    max_image_bytes: int = 10 * 1024 * 1024
    max_image_pixels: int = 25_000_000
    image_decode_seconds: float = 5.0
    image_retention_days: int = 7
    record_retention_days: int = 30
    max_quote_chars: int = 8000
    max_text_chars: int = 20000
    max_parts: int = 128
    max_quotes: int = 4
    max_active_requests: int = 4
    # 仅用于用量估算，不限制上下文，也不代表上游图片计费量。
    context_image_tokens: int = 1600
    max_model_calls: int = 12
    max_tool_calls: int = 24
    max_tool_repeats: int = 2
    max_tool_attempts: int = 2
    max_tool_result_chars: int = 8000
    max_run_seconds: float = 180.0
    final_response_reserve_seconds: float = 20.0
    delivery_timeout_seconds: float = 10.0
    image_generation_enabled: bool = False
    max_active_image_generations: int = 2
    image_generation_timeout_seconds: float = 300.0


def _values(raw: Any, *, group: bool = False) -> dict[str, Any]:
    """只接收非敏感字段；坏值不可能通过 bool('false') 意外启用功能。"""
    if not isinstance(raw, dict):
        return {}
    values: dict[str, Any] = {}
    for name, value in raw.items():
        if group and name not in GROUP_FIELDS:
            continue
        if name in _BOOL_FIELDS and isinstance(value, bool):
            values[name] = value
        elif name == "default_provider" and value in PROVIDERS:
            values[name] = value
        elif name == "image_input_providers" and isinstance(value, (list, tuple)):
            values[name] = tuple(provider for provider in PROVIDERS if provider in value)
        elif name in _LIMITS and type(value) in (int, float):
            lower, upper = _LIMITS[name]
            if lower <= value <= upper:
                if name in {"image_decode_seconds", "max_run_seconds", "final_response_reserve_seconds", "delivery_timeout_seconds", "image_generation_timeout_seconds"}:
                    values[name] = float(value)
                elif isinstance(value, int):
                    values[name] = value
    return values


def read_settings(storage: Any, group_id: str | None = None) -> TalkSettings:
    settings = replace(TalkSettings(), **_values(storage.get_value(SETTINGS_NAMESPACE, "global", {})))
    if group_id:
        settings = replace(
            settings,
            **_values(storage.get_value(SETTINGS_NAMESPACE, f"group:{group_id}", {}), group=True),
        )
    return settings


def save_settings(storage: Any, values: dict[str, Any], *, group_id: str | None = None) -> None:
    """供现有设置入口使用；只保存通过校验的非敏感设置，不接收凭据。"""
    normalized = _values(values, group=bool(group_id))
    if normalized.keys() != values.keys() - _RETIRED_FIELDS:
        raise ValueError("ai_talk 设置包含未知字段或无效值")
    key = f"group:{group_id}" if group_id else "global"
    storage.set_value(SETTINGS_NAMESPACE, key, normalized)
