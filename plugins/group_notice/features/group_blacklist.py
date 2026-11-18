from __future__ import annotations

from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply
from robot_napcat.message import Message

from plugins.group_notice.services import blacklist


ADD_TRIGGER = "#添加入退群提示黑名单"
DEL_TRIGGER = "#删除入退群提示黑名单"
SHOW_TRIGGER = "#查看入退群提示黑名单"


def _first_text(msgs: Message) -> str:
    for segment in msgs.messages:
        if segment.get("type") == Type.Msg.text:
            return str(segment.get("data", {}).get("text", ""))
    return ""


def _trigger_args(msgs: Message, trigger: str) -> str:
    text = _first_text(msgs).lstrip()
    if not text.startswith(trigger):
        return ""
    return text[len(trigger) :].strip()


def _reply_text(msgs: Message, text: str) -> None:
    if msgs.is_group and msgs.group_id:
        messages: list[tuple[str, str]] = []
        if msgs.user_id:
            messages.append((Type.Msg.at, msgs.user_id))
            messages.append((Type.Msg.text, "\n"))
        messages.append((Type.Msg.text, text))
        reply.send_group_msg(msgs.group_id, messages)
        return
    if msgs.user_id:
        reply.send_private_msg(msgs.user_id, [(Type.Msg.text, text)])


def _group_id_for_add(msgs: Message, args: str) -> tuple[str | None, str]:
    if not args:
        return msgs.group_id, ""
    group_id, _, rest = args.partition(" ")
    if group_id.isdigit():
        return group_id, rest.strip()
    if msgs.group_id:
        return msgs.group_id, args
    return None, ""


def _group_id_for_delete(msgs: Message, args: str) -> str | None:
    if not args:
        return msgs.group_id
    group_id = args.split(maxsplit=1)[0]
    return group_id if group_id.isdigit() else None


def handle_add(msgs: Message) -> None:
    group_id, reason = _group_id_for_add(msgs, _trigger_args(msgs, ADD_TRIGGER))
    if not group_id:
        _reply_text(msgs, f"请输入群号：{ADD_TRIGGER} <群号> [备注]")
        return
    blacklist.add_group(group_id, reason)
    suffix = f"；备注：{reason}" if reason else ""
    _reply_text(msgs, f"已添加入退群提示群黑名单：{group_id}{suffix}")


def handle_delete(msgs: Message) -> None:
    group_id = _group_id_for_delete(msgs, _trigger_args(msgs, DEL_TRIGGER))
    if not group_id:
        _reply_text(msgs, f"请输入群号：{DEL_TRIGGER} <群号>")
        return
    blacklist.remove_group(group_id)
    _reply_text(msgs, f"已删除入退群提示群黑名单：{group_id}")


def handle_show(msgs: Message) -> None:
    rows = blacklist.list_groups()
    if not rows:
        _reply_text(msgs, "当前没有入退群提示群黑名单。")
        return
    lines = ["入退群提示群黑名单："]
    for index, row in enumerate(rows, start=1):
        group_id = row.get("group_id", "")
        reason = str(row.get("reason") or "").strip()
        lines.append(f"{index}. {group_id}" + (f"（{reason}）" if reason else ""))
    _reply_text(msgs, "\n".join(lines))


def register(context) -> None:
    context.command(
        context.CmdType.text,
        handle_add,
        ADD_TRIGGER,
        context.Permission.admin,
        feature="group_blacklist",
        display_name="入退群提示群黑名单",
        description="管理不发送入群欢迎和退群提示的群。",
    )
    context.command(
        context.CmdType.text,
        handle_delete,
        DEL_TRIGGER,
        context.Permission.admin,
        feature="group_blacklist",
        display_name="入退群提示群黑名单",
        description="管理不发送入群欢迎和退群提示的群。",
    )
    context.command(
        context.CmdType.text,
        handle_show,
        SHOW_TRIGGER,
        context.Permission.admin,
        feature="group_blacklist",
        display_name="入退群提示群黑名单",
        description="管理不发送入群欢迎和退群提示的群。",
    )
