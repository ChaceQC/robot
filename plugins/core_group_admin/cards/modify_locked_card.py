from __future__ import annotations

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply

from plugins.core_group_admin.cards.locked_card import task_list, task_lock


def handle(msgs: Message) -> None:
    if not msgs.is_group:
        return
    msg_data = msgs.messages[0]["data"]["text"]
    card = msg_data.split("#修改固定昵称 ", 1)[1]
    with task_lock:
        exists = msgs.user_id in task_list.get(msgs.group_id, {})
        if exists:
            task_list[msgs.group_id][msgs.user_id] = card
    if not exists:
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[
                (Type.Msg.at, msgs.user_id),
                (Type.Msg.text, "\n不存在任务！"),
            ],
        )
        return

    reply.send_group_msg(
        group_id=msgs.group_id,
        messages=[
            (Type.Msg.at, msgs.user_id),
            (Type.Msg.text, "\n已修改任务!"),
        ],
    )


def register(context):
    context.command(context.CmdType.text, handle, "#修改固定昵称 ", context.Permission.users)
