from __future__ import annotations

import time

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def _is_within_one_week(timestamp: int | float) -> bool:
    return time.time() - float(timestamp) <= 7 * 24 * 60 * 60


def handle(msg: Message) -> None:
    if not (msg.is_group and msg.message_len == 1 and msg.messages[0]["type"] == Type.Msg.text):
        return

    data = reply.get_group_msg_history(group_id=msg.group_id, count=2000)
    history_data = []
    for history_msg in data["messages"]:
        for segment in history_msg["message"]:
            if segment["type"] == Type.Msg.at and segment["data"]["qq"] == msg.user_id:
                if _is_within_one_week(history_msg["time"]):
                    history_data.append(history_msg)
                break

    send_data = [
        {
            "type": Type.Msg.node,
            "data": {
                "user_id": item["user_id"],
                "nickname": item["sender"]["nickname"],
                "content": item["message"],
                "time": item["time"],
            },
        }
        for item in history_data
    ]

    if not send_data:
        reply.send_group_msg(
            group_id=msg.group_id,
            messages=[
                (Type.Msg.at, msg.user_id),
                (Type.Msg.text, " 没人艾特你哦！"),
            ],
        )
    else:
        reply.send_forward_msg(msg_list=send_data[-100:], group_id=msg.group_id)


def register(context):
    context.command(context.CmdType.text, handle, "#谁艾特我", context.Permission.users)
