from __future__ import annotations

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msgs: Message) -> None:
    qq: str = ""
    duration: int = 5
    if msgs.is_group and msgs.message_len == 3:
        qq = msgs.messages[1]["data"]["qq"]
        try:
            duration = int(msgs.messages[2]["data"]["text"].strip())
        except ValueError:
            reply.send_group_msg(
                group_id=msgs.group_id,
                messages=[
                    (Type.Msg.at, msgs.user_id),
                    (Type.Msg.text, "\n请输入正确的时间！"),
                ],
            )
            return
    elif msgs.is_group and msgs.message_len == 2:
        qq = msgs.messages[1]["data"]["qq"]

    is_ok = reply.set_group_ban(group_id=msgs.group_id, user_id=qq, duration=duration)
    if is_ok:
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[
                (Type.Msg.at, msgs.user_id),
                (Type.Msg.text, f"\n已禁言 {qq} {duration} 分钟！"),
            ],
        )
    else:
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[
                (Type.Msg.at, msgs.user_id),
                (Type.Msg.text, "\n禁言失败！"),
            ],
        )


def register(context):
    context.command(context.CmdType.text, handle, "%禁言", context.Permission.admin)
