from __future__ import annotations

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msgs: Message) -> None:
    if not msgs.is_group:
        return
    set_qq = ""
    for item in msgs.messages:
        if item["type"] == Type.Msg.at:
            set_qq = str(item["data"]["qq"])
            break
    if not set_qq:
        return

    ok = reply.set_group_admin(group_id=msgs.group_id, user_id=set_qq, enable=False)
    reply.send_group_msg(
        group_id=msgs.group_id,
        messages=[
            (Type.Msg.at, msgs.user_id),
            (Type.Msg.text, f"\n已取消{set_qq}的管理员权限" if ok else f"\n取消{set_qq}的管理员权限失败"),
        ],
    )


def register(context):
    context.command(context.CmdType.text, handle, "%下管", context.Permission.admin)
