from __future__ import annotations

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msgs: Message) -> None:
    qq: str = ""
    if (
        msgs.is_group
        and msgs.message_len == 3
        and msgs.messages[2]["type"] == Type.Msg.text
        and msgs.messages[2]["data"]["text"].strip() == ""
    ):
        qq = msgs.messages[1]["data"]["qq"]
    is_ok = reply.set_group_ban(group_id=msgs.group_id, user_id=qq, duration=0)
    if is_ok:
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[
                (Type.Msg.at, msgs.user_id),
                (Type.Msg.text, f"\n已解除 {qq} 的禁言！"),
            ],
        )
    else:
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[
                (Type.Msg.at, msgs.user_id),
                (Type.Msg.text, "\n解除禁言失败！"),
            ],
        )


def register(context):
    context.command(context.CmdType.text, handle, "%解禁", context.Permission.admin)
