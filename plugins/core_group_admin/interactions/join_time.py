from __future__ import annotations

from datetime import datetime

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msgs: Message) -> None:
    if not msgs.is_group:
        return
    if msgs.message_len == 1:
        user_info = reply.get_group_member_info(group_id=msgs.group_id, user_id=msgs.user_id)
    else:
        user_info = None
        for data in msgs.messages:
            if data["type"] == Type.Msg.at:
                user_info = reply.get_group_member_info(group_id=msgs.group_id, user_id=str(data["data"]["qq"]))
                break
        if user_info is None:
            user_info = reply.get_group_member_info(group_id=msgs.group_id, user_id=msgs.user_id)

    join_time_str = datetime.fromtimestamp(user_info["join_time"]).strftime("%Y年%m月%d日 %H:%M:%S")
    reply.send_group_msg(
        group_id=msgs.group_id,
        messages=[
            (Type.Msg.at, msgs.user_id),
            (Type.Msg.text, f"\n{join_time_str}"),
        ],
    )


def register(context):
    context.command(context.CmdType.text, handle, "#查询进群时间", context.Permission.users)
