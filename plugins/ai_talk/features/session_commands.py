from __future__ import annotations

from typing import Any

from plugins._shared.ai_media.sending import MessageSender, ReplyTarget, qq_plain_text
from plugins.ai_talk.messaging.inputs import USER_BODY_PREFIX
from plugins.ai_talk.sessions import state
from plugins.ai_talk.settings.config import MAX_AI_TALK

DS_BLACK_GROUP_NAMESPACE = "ai_talk_black_groups"
LUNA_BLACK_GROUP_NAMESPACE = "ai_talk_luna_black_groups"


def _black_group_namespace(provider: str) -> str:
    return LUNA_BLACK_GROUP_NAMESPACE if provider == "luna" else DS_BLACK_GROUP_NAMESPACE


def is_group_blacklisted(provider: str, group_id: str | None) -> bool:
    return bool(group_id) and str(group_id) in state.storage.feature_items(_black_group_namespace(provider))


def manage_group_blacklist(
    msg: ReplyTarget, provider: str, command_text: str, sender: MessageSender, *, owner: bool,
) -> None:
    if not owner:
        sender.send_text(msg, "仅主人可以管理 AI 群黑名单。", at_sender=msg.is_group)
        return
    parts = command_text.split()
    if len(parts) != 2 or parts[0] not in {"添加群黑名单", "移除群黑名单"} or not parts[1].isdigit():
        prefix = "#luna" if provider == "luna" else "#ds"
        sender.send_text(
            msg,
            f"格式：{prefix} 添加群黑名单 群号\n或：{prefix} 移除群黑名单 群号",
            at_sender=msg.is_group,
        )
        return

    group_id = parts[1]
    namespace = _black_group_namespace(provider)
    source_name = "Luna" if provider == "luna" else "DS"
    if parts[0] == "添加群黑名单":
        if is_group_blacklisted(provider, group_id):
            sender.send_text(msg, f"该群已在 {source_name} 黑名单中！", at_sender=msg.is_group)
            return
        state.storage.set_feature_item(namespace, group_id)
        sender.send_text(msg, f"{source_name} 群黑名单添加成功！", at_sender=msg.is_group)
        return

    if not is_group_blacklisted(provider, group_id):
        sender.send_text(msg, f"该群不在 {source_name} 黑名单中！", at_sender=msg.is_group)
        return
    state.storage.delete_feature_item(namespace, group_id)
    sender.send_text(msg, f"{source_name} 群黑名单移除成功！", at_sender=msg.is_group)


def show_remained_times(msg: ReplyTarget, sender: MessageSender, *, owner: bool) -> None:
    remaining = "不限" if owner else max(0, MAX_AI_TALK - state.get_count(msg.user_id))
    sender.send_text(msg, f"\n剩余对话次数：{remaining}", at_sender=True)


def clear_all_record(msg: ReplyTarget, cmd_msg: str, sender: MessageSender, *, owner: bool) -> None:
    parts = cmd_msg.split()
    if len(parts) > 2 or (len(parts) == 2 and not parts[1].isdigit()):
        sender.send_text(msg, "格式：清空对话记录；主人可附加目标 QQ 号。", at_sender=True)
        return
    target = parts[1] if len(parts) == 2 else msg.user_id
    if target != msg.user_id and not owner:
        sender.send_text(msg, "只能清空本人的对话记录。", at_sender=True)
        return
    state.clear(target, reset_count=owner)
    sender.send_text(msg, "已停止该 QQ 号的旧请求并清空对话记录。", at_sender=msg.is_group)


def reset_times(msg: ReplyTarget, cmd_msg: str, sender: MessageSender, *, owner: bool) -> None:
    if not owner:
        sender.send_text(msg, "仅主人可以重置对话次数。", at_sender=True)
        return
    parts = cmd_msg.split()
    if len(parts) != 2 or not parts[1].isdigit():
        sender.send_text(msg, "格式：重置对话次数 QQ号", at_sender=True)
        return
    state.reset_count(parts[1])
    sender.send_text(msg, "已重置对话次数！", at_sender=msg.is_group)


def history_text(item: dict[str, Any]) -> str:
    if item.get("_context_supplement"):
        return ""
    if "body_text" in item:
        return item["body_text"]
    user = item.get("role") == "user"
    content = item.get("content")
    if isinstance(content, str):
        return "" if user and content.startswith("[本轮执行状态] ") else content
    if not isinstance(content, list):
        return ""
    texts = [
        str(part.get("text", "")) for part in content
        if isinstance(part, dict) and part.get("type") in {"text", "input_text", "output_text"}
    ]
    if user:
        bodies = [text.removeprefix(USER_BODY_PREFIX) for text in texts if text.startswith(USER_BODY_PREFIX)]
        if bodies or "trigger" in item:
            return "".join(bodies).strip()
    return "\n".join(texts)


def show_history(msg: ReplyTarget, sender: MessageSender) -> None:
    if msg.is_group:
        sender.send_text(msg, "请私聊机器人查看对话历史")
        return

    history = []
    for item in state.snapshot(msg.user_id, include_count=False)["messages"]:
        if item.get("role") not in {"user", "assistant"} or item.get("tool_calls"):
            continue
        content = history_text(item)
        if item["role"] == "assistant" and content:
            content = qq_plain_text(content)
        if content:
            speaker = msg.user_id if item["role"] == "user" else msg.self_id
            history.append((speaker, content if len(content) <= 1000 else content[:1000] + "..."))
    sender.send_nodes(msg, history or [(msg.self_id, "暂无对话")])
