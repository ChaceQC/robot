from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from itertools import chain
from typing import Any, Callable

from plugins._shared.ai_media.image_inputs import ImageInputError
from plugins.ai_talk.settings.config import (
    IMAGE_TOOLS_PROMPT, READ_ONLY_TOOLS_CONFIG, SYSTEM_PROMPT, SYSTEM_PROMPT_VERSION, TOOLS_CONFIG,
)
from plugins.ai_talk.settings.runtime import TalkSettings


# 旧历史可能包含此标记；不再根据旧 token 窗口裁剪请求。
CONTEXT_WINDOW_KEY = "_context_start_turn"
IMAGE_TYPES = {"image_ref", "input_image", "image_url"}
_LEGACY_MESSAGE_KEYS = {"prefix", "reasoning_content", CONTEXT_WINDOW_KEY}


class ContextImageLimitError(ValueError):
    pass


class ImageCapabilityError(ValueError):
    pass


def current_system_message() -> dict[str, Any]:
    return {"role": "system", "content": SYSTEM_PROMPT, "prompt_version": SYSTEM_PROMPT_VERSION}


def migrate_system_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """历史 system/developer 属于插件旧规则；保留用户、助手和工具的原始内容。"""
    return [current_system_message(), *(
        copy.deepcopy(message) for message in messages
        if message.get("role") not in {"system", "developer"}
    )]


def _text_tokens(text: str) -> int:
    # 仅作统计，不用于限制请求；与上游实际 usage 分开。
    return (len(text.encode("utf-8")) + 2) // 3


def _message_cost(message: dict[str, Any], image_tokens: int) -> int:
    content = message.get("content")
    tokens = 8
    if isinstance(content, list):
        for part in content:
            if part.get("type") == "input_image":
                tokens += image_tokens
            else:
                tokens += _text_tokens(str(part.get("text") or ""))
    else:
        tokens += _text_tokens(str(content or ""))
    if message.get("tool_calls"):
        tokens += _text_tokens(json.dumps(message["tool_calls"], ensure_ascii=False, separators=(",", ":")))
    return tokens


def _validate_pairs(messages: list[dict[str, Any]]) -> None:
    pending: set[str] = set()
    for message in messages:
        role = message.get("role")
        if role == "tool":
            call_id = message.get("tool_call_id")
            if call_id not in pending:
                raise ValueError("历史中存在未配对的工具结果")
            pending.remove(call_id)
        elif role in {"user", "assistant"}:
            if pending:
                raise ValueError("历史中存在缺少结果的工具调用")
            for call in message.get("tool_calls") or []:
                call_id = call.get("id") or call.get("call_id")
                if not isinstance(call_id, str) or not call_id or call_id in pending:
                    raise ValueError("历史工具调用 ID 无效")
                pending.add(call_id)
    if pending:
        raise ValueError("当前工具回合尚未配对完成")


@dataclass(frozen=True, slots=True)
class ContextSelection:
    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]]
    omitted_turns: int
    estimated_input_tokens: int
    image_count: int
    compacted: bool


def _resolve_image(
    part: dict[str, Any], image_loader: Callable[[str], dict[str, Any]] | None,
) -> dict[str, Any]:
    if part["type"] == "image_ref":
        if image_loader is None or not part.get("image_id"):
            raise ImageInputError("图片引用无法读取，请重新提供图片。")
        image = image_loader(str(part["image_id"]))
    else:
        url = part.get("image_url")
        if isinstance(url, dict):
            url = url.get("url")
        image = {"type": "input_image", "image_url": url, "detail": part.get("detail", "auto")}
    url = image.get("image_url")
    if not isinstance(url, str) or not url.startswith(("data:image/", "https://", "http://")):
        raise ImageInputError("图片尚未转换为可读取的图像内容。")
    return image


def select_context(
    messages: list[dict[str, Any]], settings: TalkSettings, *,
    history_message_count: int = 0,
    image_input_enabled: bool = False,
    image_loader: Callable[[str], dict[str, Any]] | None = None,
) -> ContextSelection:
    """按入轮前的历史边界准备请求，不改写原历史。"""
    system = current_system_message()
    tools = READ_ONLY_TOOLS_CONFIG
    if settings.image_generation_enabled:
        tools = TOOLS_CONFIG
        system["content"] += "\n" + IMAGE_TOOLS_PROMPT
    prepared = [system]
    current_images: list[tuple[list[dict[str, Any]], int]] = []
    history_images: list[list[tuple[list[dict[str, Any]], int]]] = []
    for index, message in enumerate(messages):
        if message.get("role") in {"system", "developer"} or message.get("prefix") is True:
            continue
        content = message.get("content")
        image_indexes = []
        if isinstance(content, list):
            for part_index, part in enumerate(content):
                if not isinstance(part, dict):
                    raise ValueError("历史消息内容块无效")
                if part.get("type") in IMAGE_TYPES:
                    image_indexes.append(part_index)
        if image_indexes or not _LEGACY_MESSAGE_KEYS.isdisjoint(message):
            message = {key: value for key, value in message.items() if key not in _LEGACY_MESSAGE_KEYS}
        if image_indexes:
            content = content.copy()
            message["content"] = content
            slots = [(content, part_index) for part_index in image_indexes]
            if index < history_message_count:
                history_images.append(slots)
            else:
                current_images.extend(slots)
        prepared.append(message)
    _validate_pairs(prepared)

    if current_images:
        if not image_input_enabled:
            raise ImageCapabilityError("当前入口尚未配置原生图像输入能力。")
        if len(current_images) > settings.max_images:
            raise ContextImageLimitError(
                f"当前轮次的图片数量为 {len(current_images)} 张，超过上限 {settings.max_images} 张。"
                "请分次处理图片或调整 max_images；本人的历史已保留。"
            )

    image_count = 0
    compacted = False
    # 本轮图片优先；旧图从近到远填充余量，最终消息和块顺序不变。
    for slots, historical in ((current_images, False), (chain.from_iterable(reversed(history_images)), True)):
        for content, index in slots:
            if not image_input_enabled:
                reason = "当前入口未启用看图"
            elif image_count >= settings.max_images:
                reason = "超过本次图片数量上限"
            else:
                try:
                    content[index] = _resolve_image(content[index], image_loader)
                except ImageInputError:
                    if not historical:
                        raise
                    reason = "无法读取图片内容"
                else:
                    image_count += 1
                    continue
            content[index] = {"type": "text", "text": f"[历史图片不可用：{reason}。]"}
            compacted = True

    tokens = _text_tokens(json.dumps(tools, ensure_ascii=False, separators=(",", ":")))
    tokens += sum(_message_cost(message, settings.context_image_tokens) for message in prepared)
    return ContextSelection(prepared, tools, 0, tokens, image_count, compacted)
