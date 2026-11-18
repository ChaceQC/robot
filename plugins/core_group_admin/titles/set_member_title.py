from __future__ import annotations

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msgs: Message) -> None:
    if not msgs.is_group or msgs.message_len != 3:
        return
    if msgs.messages[0]["data"]["text"] != "置头衔":
        return

    user_id = str(msgs.messages[1]["data"]["qq"])
    title = msgs.messages[2]["data"]["text"].strip()
    is_ok = reply.set_group_special_title(group_id=msgs.group_id, user_id=user_id, special_title=title)
    if is_ok:
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[
                (Type.Msg.at, msgs.user_id),
                (Type.Msg.text, f"\n已设置{user_id}的群头衔为：{title}"),
            ],
        )
    else:
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[
                (Type.Msg.at, msgs.user_id),
                (Type.Msg.text, "\n设置群头衔失败！"),
            ],
        )


def register(context):
    context.command(context.CmdType.text, handle, "置头衔", context.Permission.admin)
