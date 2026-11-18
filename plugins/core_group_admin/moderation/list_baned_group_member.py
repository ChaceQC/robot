from __future__ import annotations

from datetime import datetime

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msgs: Message) -> None:
    if not msgs.is_group:
        return
    ban_list = reply.get_group_shut_list(group_id=msgs.group_id)
    if len(ban_list) == 0:
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[(Type.Msg.text, "本群没有被禁言用户！")],
        )
        return

    send_str = "被禁言用户列表：\n"
    for index, user in enumerate(ban_list, start=1):
        remaining_time = datetime.fromtimestamp(user["shutUpTime"]).strftime("%Y-%m-%d %H:%M:%S")
        qq = user["uin"]
        name = user["nick"] if user["remark"] == "" else user["remark"]
        send_str += f"{index}.[{name}（{qq}）]\n  解禁时间：{remaining_time}\n"
    reply.send_group_msg(group_id=msgs.group_id, messages=[(Type.Msg.text, send_str)])


def register(context):
    context.command(context.CmdType.text, handle, "%查看禁言列表", context.Permission.owner)
