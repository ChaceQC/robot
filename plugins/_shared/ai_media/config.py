"""GPT Image 配置；每次处理命令时从环境变量读取最新值。

支持 GPT_IMAGE_BASE_URL、GPT_IMAGE_API_KEY、GPT_IMAGE_MODEL 和
GPT_IMAGE_MAX_PER_USER。
"""

from __future__ import annotations

import os


DEFAULT_MODEL = "gpt-image-2.5"
DEFAULT_MAX_PER_USER = 30


def get_settings() -> tuple[str, str, str, int]:
    """Return base URL, API key, model, and per-user cumulative quota."""
    base_url = os.environ.get("GPT_IMAGE_BASE_URL", "").strip()
    api_key = os.environ.get("GPT_IMAGE_API_KEY", "").strip()
    model = os.environ.get("GPT_IMAGE_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL

    try:
        max_per_user = int(os.environ.get("GPT_IMAGE_MAX_PER_USER", str(DEFAULT_MAX_PER_USER)))
    except (TypeError, ValueError):
        max_per_user = DEFAULT_MAX_PER_USER
    if max_per_user < 1:
        max_per_user = DEFAULT_MAX_PER_USER

    return base_url, api_key, model, max_per_user
