from __future__ import annotations

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_core.persistence.storage import get_storage
from robot_napcat.api.utils import reply

from plugins.core_group_admin.services.title_rules import title_is_allowed


def handle(msgs: Message) -> None:
    if not msgs.is_group or msgs.message_len != 1:
        return
    if msgs.group_id in get_storage().feature_items("sup_group"):
        return

    text = msgs.messages[0]["data"]["text"]
    title = text.split("我要头衔", 1)[1].strip()
    is_ok = bool(title) and title_is_allowed(title) and reply.set_group_special_title(
        group_id=msgs.group_id,
        user_id=msgs.user_id,
        special_title=title,
    )
    if is_ok:
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[
                (Type.Msg.at, msgs.user_id),
                (Type.Msg.text, f"\n已设置你的群头衔为：{title}"),
            ],
        )
    else:
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[
                (Type.Msg.at, msgs.user_id),
                (Type.Msg.text, "\n设置群头衔失败！"),
            ],
        )


def register(context):
    context.command(context.CmdType.text, handle, "我要头衔", context.Permission.users)
