from __future__ import annotations

import copy
import os
import threading
from typing import Any

from openai import OpenAI

from plugins.ai_talk.services.context import ContextSelection
from plugins.ai_talk.services.responses_stream import (
    CompletionCancelled, CompletionError, StreamCompletion, stream_completion,
)
from plugins.ai_talk.settings.config import TOOLS_CONFIG
from plugins.ai_talk.settings.providers import ProviderProfile, provider_profile


_clients: dict[str, OpenAI] = {}
_client_settings: dict[str, tuple[str, str, float]] = {}
_client_lock = threading.Lock()


def _provider_settings(profile: ProviderProfile) -> tuple[str, str]:
    api_key = os.getenv(profile.key_env)
    if not api_key:
        raise RuntimeError(f"缺少环境变量 {profile.key_env}")
    if not profile.base_url:
        raise RuntimeError(f"缺少环境变量 {profile.url_env}")
    return api_key, profile.base_url


def get_client(provider: str = "ds", *, profile: ProviderProfile | None = None) -> OpenAI:
    """返回指定 AI 服务商复用的客户端与连接池。"""

    profile = profile or provider_profile(provider)
    if profile.name != provider:
        raise ValueError("AI 服务商与请求档案不一致")
    api_key, base_url = _provider_settings(profile)
    settings = (api_key, base_url, profile.timeout_seconds)

    with _client_lock:
        if provider not in _clients or _client_settings.get(provider) != settings:
            _clients[provider] = OpenAI(
                api_key=api_key,
                base_url=base_url,
                timeout=profile.timeout_seconds,
                max_retries=0,
            )
            _client_settings[provider] = settings
        return _clients[provider]


def warm_client(provider: str = "ds") -> bool:
    """在插件加载阶段完成客户端初始化，避免首轮对话承担初始化成本。"""

    profile = provider_profile(provider)
    if not os.getenv(profile.key_env) or not profile.base_url:
        return False
    get_client(provider, profile=profile)
    return True


def build_completion_request(
    selection: ContextSelection,
    user_id: str,
    provider: str = "ds",
    *,
    profile: ProviderProfile | None = None,
) -> dict[str, Any]:
    profile = profile or provider_profile(provider)
    if profile.name != provider:
        raise ValueError("AI 服务商与请求档案不一致")
    request = {
        "model": profile.model,
        "input": _encode_response_input(selection.messages),
        "tools": prepare_response_tools(TOOLS_CONFIG),
        "tool_choice": "auto",
    }
    if profile.reasoning_effort is not None:
        request["reasoning"] = {"effort": profile.reasoning_effort}
    if profile.store is not None:
        request["store"] = profile.store
    if profile.send_user_id:
        request["extra_body"] = {"user_id": str(user_id)}
    return request


def _encode_response_input(
    messages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """将已准备的聊天消息转换为 Responses input items。"""

    response_input: list[dict[str, Any]] = []
    for message in messages:
        role = message.get("role")
        if role in {"system", "user", "assistant"}:
            content = message.get("content")
            tool_calls = message.get("tool_calls") or []
            if content:
                if isinstance(content, list):
                    converted = []
                    for part in content:
                        kind = part.get("type")
                        if kind in {"text", "input_text", "output_text"}:
                            converted.append({"type": "input_text", "text": str(part.get("text") or "")})
                        elif kind == "input_image":
                            converted.append(part)
                        else:
                            raise ValueError("历史消息包含不支持的内容块")
                    content = converted
                response_input.append({"role": role, "content": content})
            for tool_call in tool_calls:
                function = tool_call.get("function") or {}
                response_input.append(
                    {
                        "type": "function_call",
                        "call_id": tool_call.get("id") or tool_call.get("call_id", ""),
                        "name": function.get("name", ""),
                        "arguments": function.get("arguments", "{}"),
                    }
                )
            continue

        if role == "tool":
            response_input.append(
                {
                    "type": "function_call_output",
                    "call_id": message.get("tool_call_id", ""),
                    "output": message.get("content") or "",
                }
            )
    return response_input


def prepare_response_tools(
    tools: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """将 Chat Completions 的嵌套函数定义转换为 Responses 函数工具定义。"""

    response_tools: list[dict[str, Any]] = []
    for tool in tools:
        if tool.get("type") != "function":
            response_tools.append(copy.deepcopy(tool))
            continue

        function = copy.deepcopy(tool.get("function") or {})
        response_tools.append({"type": "function", **function})
    return response_tools
