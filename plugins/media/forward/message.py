from __future__ import annotations

import time

from robot_napcat.message import Message
from robot_napcat.api.utils import reply


def handle(msg: Message) -> None:
    msg_id = msg.messages[0]["data"]["id"]
    to_group_id = " ".join(msg.messages[1]["data"]["text"].split(" ")[1:])

    times = 3
    while times > 0:
        try:
            reply.get_forward_msg(msg_id)
        except Exception:
            pass
        times -= 1
    time.sleep(3)
    reply.forward_group_single_msg(group_id=to_group_id, message_id=msg_id)


def register(context):
    context.command(context.CmdType.text, handle, "*转发", context.Permission.admin, feature="forward_msg")
