from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from plugins.ai_talk.settings.config import (
    DEEPSEEK_BASE_URL, DEEPSEEK_MODEL, DEEPSEEK_TIMEOUT_SECONDS,
    LUNA_MODEL, LUNA_TIMEOUT_SECONDS,
)


PROFILE_VERSION = "responses-r2-v1"
_REASONING_EFFORTS = {"none", "minimal", "low", "medium", "high", "xhigh", "max"}


@dataclass(frozen=True, slots=True)
class ProviderProfile:
    name: str
    model: str
    key_env: str
    url_env: str
    base_url: str = field(repr=False)
    timeout_seconds: float
    reasoning_effort: str | None
    store: bool | None
    send_user_id: bool
    version: str = PROFILE_VERSION


def provider_profile(provider: str) -> ProviderProfile:
    """仅解析非敏感请求档案；不读密钥，不根据模型名称推断视觉能力。"""
    if provider == "ds":
        prefix, key_env, url_env = "DS", "DS_API_KEY", "DS_BASE_URL"
        default_model, default_url = DEEPSEEK_MODEL, DEEPSEEK_BASE_URL
        default_timeout = DEEPSEEK_TIMEOUT_SECONDS
    elif provider == "luna":
        prefix, key_env, url_env = "LUNA", "LUNA_KEY", "LUNA_URL"
        default_model, default_url = LUNA_MODEL, ""
        default_timeout = LUNA_TIMEOUT_SECONDS
    else:
        raise ValueError("未知 AI 服务商")

    model = os.getenv(f"{prefix}_MODEL", default_model).strip()
    if not model or len(model) > 256 or any(character.isspace() for character in model):
        raise ValueError(f"{prefix}_MODEL 配置无效")
    base_url = os.getenv(url_env, default_url).strip()
    if base_url:
        try:
            parsed = urlsplit(base_url)
            valid_url = parsed.scheme in {"http", "https"} and bool(parsed.hostname)
            valid_url = valid_url and not (parsed.username or parsed.password or parsed.query or parsed.fragment)
        except ValueError:
            valid_url = False
        if not valid_url:
            raise ValueError(f"{url_env} 必须是不含鉴权信息的 HTTP(S) 地址")
    try:
        timeout = float(os.getenv(f"{prefix}_TIMEOUT_SECONDS", str(default_timeout)))
    except ValueError:
        raise ValueError(f"{prefix}_TIMEOUT_SECONDS 配置无效") from None
    if not math.isfinite(timeout) or not 1 <= timeout <= 600:
        raise ValueError(f"{prefix}_TIMEOUT_SECONDS 须在 1–600 秒之间")
    # 保留两个现有入口的 max 默认值，允许分别配置；off 表示省略该参数。
    effort = os.getenv(f"{prefix}_REASONING_EFFORT", "max").strip().lower()
    if effort not in _REASONING_EFFORTS | {"off"}:
        raise ValueError(f"{prefix}_REASONING_EFFORT 配置无效")
    return ProviderProfile(
        provider, model, key_env, url_env, base_url, timeout,
        None if effort == "off" else effort,
        False if provider == "luna" else None, provider == "ds",
    )
