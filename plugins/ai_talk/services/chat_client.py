from __future__ import annotations

import copy
import os
import threading
from typing import Any, Callable

from openai import OpenAI

from plugins.gpt_image.services.image_inputs import ImageInputError
from plugins.ai_talk.services.context import migrate_system_messages
from plugins.ai_talk.services.responses_stream import (
    CompletionCancelled, CompletionError, StreamCompletion, stream_completion,
)
from plugins.ai_talk.settings.config import TOOLS_CONFIG
from plugins.ai_talk.settings.providers import ProviderProfile, provider_profile


_clients: dict[str, OpenAI] = {}
_client_settings: dict[str, tuple[str, str, float]] = {}
_client_lock = threading.Lock()


class ImageCapabilityError(ValueError):
    pass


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
    messages: list[dict[str, Any]],
    user_id: str,
    provider: str = "ds",
    *,
    image_loader: Callable[[str], dict[str, Any]] | None = None,
    image_input_enabled: bool = False,
    max_images: int = 16,
    profile: ProviderProfile | None = None,
) -> dict[str, Any]:
    profile = profile or provider_profile(provider)
    if profile.name != provider:
        raise ValueError("AI 服务商与请求档案不一致")
    request = {
        "model": profile.model,
        "input": prepare_response_input(
            messages, image_loader=image_loader,
            image_input_enabled=image_input_enabled, max_images=max_images,
        ),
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


def prepare_request_messages(
    messages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """规则只注入一次；历史动态内容不重写，内部推理不伪装成可回放文本。"""

    prepared: list[dict[str, Any]] = []
    for original in migrate_system_messages(messages):
        if original.get("prefix") is True:
            continue
        message = copy.deepcopy(original)
        message.pop("prefix", None)
        message.pop("reasoning_content", None)
        prepared.append(message)
    return prepared


def prepare_response_input(
    messages: list[dict[str, Any]],
    *,
    image_loader: Callable[[str], dict[str, Any]] | None = None,
    image_input_enabled: bool = False,
    max_images: int = 16,
) -> list[dict[str, Any]]:
    """将数据库中的 Chat Completions 消息转换为 Responses input items。"""

    response_input: list[dict[str, Any]] = []
    image_count = 0
    for message in prepare_request_messages(messages):
        role = message.get("role")
        if role in {"system", "user", "assistant"}:
            content = message.get("content")
            tool_calls = message.get("tool_calls") or []
            if content:
                if isinstance(content, list):
                    converted = []
                    for part in content:
                        if not isinstance(part, dict):
                            raise ValueError("历史消息内容块无效")
                        kind = part.get("type")
                        if kind in {"text", "input_text", "output_text"}:
                            converted.append({"type": "input_text", "text": str(part.get("text") or "")})
                            continue
                        if kind not in {"image_ref", "input_image", "image_url"}:
                            raise ValueError("历史消息包含不支持的内容块")
                        if not image_input_enabled:
                            raise ImageCapabilityError("当前入口尚未配置原生图像输入能力。")
                        image_count += 1
                        if image_count > max_images:
                            raise ImageInputError(f"本轮及历史中的图片合计超过 {max_images} 张输入上限，请调整上限或重新整理会话。")
                        if kind == "image_ref":
                            if image_loader is None or not part.get("image_id"):
                                raise ImageInputError("图片引用无法读取，请重新提供图片。")
                            image_part = image_loader(str(part["image_id"]))
                        else:
                            image_url = part.get("image_url")
                            if isinstance(image_url, dict):
                                image_url = image_url.get("url")
                            image_part = {
                                "type": "input_image", "image_url": image_url,
                                "detail": part.get("detail", "auto"),
                            }
                        url = image_part.get("image_url")
                        if not isinstance(url, str) or not url.startswith(("data:image/", "https://", "http://")):
                            raise ImageInputError("图片尚未转换为可读取的图像内容。")
                        converted.append(image_part)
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


def request_context_chars(request: dict[str, Any]) -> int:
    return sum(_input_item_size(item) for item in request.get("input", []))


def _input_item_size(item: dict[str, Any]) -> int:
    content = item.get("content")
    size = (
        sum(len(str(part.get("text") or "")) for part in content if isinstance(part, dict))
        if isinstance(content, list) else len(str(content or ""))
    )
    size += len(str(item.get("output") or ""))
    size += len(str(item.get("name") or ""))
    size += len(str(item.get("arguments") or ""))
    return size
