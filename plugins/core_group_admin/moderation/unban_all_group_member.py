from __future__ import annotations

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msgs: Message) -> None:
    if not msgs.is_group:
        return
    ban_list = reply.get_group_shut_list(group_id=msgs.group_id)
    is_ok = True
    for user in ban_list:
        is_ok = reply.set_group_ban(group_id=msgs.group_id, user_id=user["uin"], duration=0)
    if is_ok:
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[(Type.Msg.text, "已解除本群全部禁言！")],
        )
    else:
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[(Type.Msg.text, "解除全部禁言失败！")],
        )


def register(context):
    context.command(context.CmdType.text, handle, "%解除全部禁言", context.Permission.owner)
