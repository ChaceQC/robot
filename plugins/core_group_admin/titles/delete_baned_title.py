from __future__ import annotations

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply

from plugins.core_group_admin.services.title_rules import delete_baned_title, get_baned_titles


def handle(msgs: Message) -> None:
    if not msgs.is_group or msgs.message_len != 1:
        return

    text = msgs.messages[0]["data"]["text"]
    baned_title = text.split("#删除头衔违禁词 ", 1)[1].strip()
    if baned_title not in get_baned_titles():
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[
                (Type.Msg.at, msgs.user_id),
                (Type.Msg.text, "\n违禁词不存在！"),
            ],
        )
        return

    delete_baned_title(baned_title)
    reply.send_group_msg(
        group_id=msgs.group_id,
        messages=[
            (Type.Msg.at, msgs.user_id),
            (Type.Msg.text, "\n删除违禁词成功！"),
        ],
    )


def register(context):
    context.command(context.CmdType.text, handle, "#删除头衔违禁词 ", context.Permission.admin)
