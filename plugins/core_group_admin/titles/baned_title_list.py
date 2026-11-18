from __future__ import annotations

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply

from plugins.core_group_admin.services.title_rules import baned_titles, normalize_mode


def handle(msgs: Message) -> None:
    if not msgs.is_group or msgs.message_len != 1:
        return

    send_str = "违禁词列表：\n"
    for index, title in enumerate(baned_titles, start=1):
        mode = normalize_mode(baned_titles[title])
        if mode == 1:
            send_str += f"{index}.【模糊】 "
        elif mode == 2:
            send_str += f"{index}.【精确】 "
        elif mode == 3:
            send_str += f"{index}.【正则】 "
        send_str += f"{title}\n"

    reply.send_group_msg(
        group_id=msgs.group_id,
        messages=[
            (Type.Msg.at, msgs.user_id),
            (Type.Msg.text, "\n" + send_str),
        ],
    )


def register(context):
    context.command(context.CmdType.text, handle, "#头衔违禁词列表", context.Permission.users)
