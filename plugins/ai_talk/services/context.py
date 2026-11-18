from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from typing import Any

from plugins.ai_talk.settings.config import SYSTEM_PROMPT, SYSTEM_PROMPT_VERSION, TOOLS_CONFIG
from plugins.ai_talk.settings.runtime import TalkSettings


# 旧历史可能包含此标记；不再根据旧 token 窗口裁剪请求。
CONTEXT_WINDOW_KEY = "_context_start_turn"
IMAGE_TYPES = {"image_ref", "input_image", "image_url"}


class ContextImageLimitError(ValueError):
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


def _message_cost(message: dict[str, Any], image_tokens: int) -> tuple[int, int]:
    content = message.get("content")
    images = 0
    tokens = 8
    if isinstance(content, list):
        for part in content:
            if not isinstance(part, dict):
                raise ValueError("历史消息内容块无效")
            if part.get("type") in IMAGE_TYPES:
                images += 1
                tokens += image_tokens
            else:
                tokens += _text_tokens(str(part.get("text") or ""))
    else:
        tokens += _text_tokens(str(content or ""))
    if message.get("tool_calls"):
        tokens += _text_tokens(json.dumps(message["tool_calls"], ensure_ascii=False, separators=(",", ":")))
    return tokens, images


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
    start_turn: int
    omitted_turns: int
    estimated_input_tokens: int
    image_count: int
    compacted: bool


def select_context(messages: list[dict[str, Any]], settings: TalkSettings) -> ContextSelection:
    """不设本地 token 上限；仅按图片数量筛选旧图文轮次，保留原始历史。"""
    prepared = migrate_system_messages(messages)
    groups: list[list[dict[str, Any]]] = []
    for message in prepared[1:]:
        if message.get("prefix") is True:
            continue
        if (message.get("role") == "user" and not message.get("_context_supplement")) or not groups:
            groups.append([])
        groups[-1].append(message)
    fixed_cost = _message_cost(prepared[0], settings.context_image_tokens)[0]
    fixed_cost += _text_tokens(json.dumps(TOOLS_CONFIG, ensure_ascii=False, separators=(",", ":")))
    costs = [tuple(map(sum, zip(*(
        _message_cost(message, settings.context_image_tokens) for message in group
    )))) for group in groups]
    selected = list(range(len(groups)))
    latest_image = next((index for index in range(len(groups) - 1, -1, -1) if costs[index][1]), None)
    # 没有新图的追问必须继续提供最近图文轮次，不能只剩“[图片]”占位。
    pinned = latest_image if groups and not costs[-1][1] else None

    def totals() -> tuple[int, int]:
        notice_cost = 128 if len(selected) < len(groups) else 0
        return (
            fixed_cost + notice_cost + sum(costs[index][0] for index in selected),
            sum(costs[index][1] for index in selected),
        )

    tokens, images = totals()
    compacted = images > settings.max_images
    while images > settings.max_images:
        removable = next((
            index for index in selected
            if index not in {len(groups) - 1, pinned} and costs[index][1]
        ), None)
        if removable is None:
            break
        selected.remove(removable)
        tokens, images = totals()
    if images > settings.max_images:
        raise ContextImageLimitError(
            f"当前轮次及必须保留的最近图文中，图片数量为 {images} 张，超过上限 {settings.max_images} 张。"
            "请分次处理图片或调整 max_images；本人的历史已保留。"
        )
    omitted = len(groups) - len(selected)
    result = [prepared[0]]
    if omitted:
        result.append({
            "role": "user",
            "content": (
                f"[上下文范围说明] 因图片数量上限，本次未包含 {omitted} 个早期图文轮次，原始历史仍保留。"
                "下文保留的图片均有实际图像内容；更早的图片需要用户明确引用后恢复，不可凭占位或猜测回答。"
            ),
        })
    for index in selected:
        _validate_pairs(groups[index])
        result.extend(groups[index])
    return ContextSelection(result, selected[0] if selected else 0, omitted, tokens, images, compacted)
