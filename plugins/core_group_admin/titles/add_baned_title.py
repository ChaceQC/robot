from __future__ import annotations

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply

from plugins.core_group_admin.services.title_rules import add_baned_title, get_baned_titles, normalize_mode


def handle(msgs: Message) -> None:
    if not msgs.is_group or msgs.message_len != 1:
        return

    text = msgs.messages[0]["data"]["text"]
    parts = text.split(" ", 2)
    if len(parts) < 3 or not parts[2].strip():
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[
                (Type.Msg.at, msgs.user_id),
                (Type.Msg.text, "\n格式：#添加头衔违禁词 <1模糊|2精确|3正则> <词>"),
            ],
        )
        return

    try:
        mode = normalize_mode(int(parts[1]))
    except ValueError:
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[
                (Type.Msg.at, msgs.user_id),
                (Type.Msg.text, "\n模式必须是 1、2 或 3。"),
            ],
        )
        return

    baned_title = parts[2].strip()
    if baned_title in get_baned_titles():
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[
                (Type.Msg.at, msgs.user_id),
                (Type.Msg.text, "\n违禁词已存在！"),
            ],
        )
        return

    add_baned_title(baned_title, mode)
    reply.send_group_msg(
        group_id=msgs.group_id,
        messages=[
            (Type.Msg.at, msgs.user_id),
            (Type.Msg.text, "\n添加违禁词成功！"),
        ],
    )


def register(context):
    context.command(context.CmdType.text, handle, "#添加头衔违禁词 ", context.Permission.admin)
