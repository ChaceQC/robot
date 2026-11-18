from __future__ import annotations

from plugins.core_system_info.reports import system_report
from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msg: Message) -> None:
    if msg.is_group:
        reply.send_group_msg(
            msg.group_id,
            messages=[
                (Type.Msg.reply, msg.message_id),
                (Type.Msg.image, system_report.get_png()),
            ],
        )
    else:
        reply.send_private_msg(msg.user_id, messages=[(Type.Msg.image, system_report.get_png())])


def register(context):
    context.command(context.CmdType.text, handle, "#系统信息", context.Permission.admin)
