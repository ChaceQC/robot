from __future__ import annotations

import os

from plugins.ai_tools.rendering.markdown_renderer import markdown_to_image
from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msg: Message) -> None:
    if msg.message_len != 1 or msg.messages[0]["type"] != Type.Msg.text:
        return

    text = msg.messages[0]["data"]["text"].split("#md转图片")[1].strip()
    file_path = os.path.abspath(os.path.join("files", f"{msg.user_id}_{msg.message_id}.jpg"))
    markdown_to_image(text, file_path, "github")

    try:
        if msg.is_group:
            reply.send_group_msg(
                msg.group_id,
                messages=[
                    (Type.Msg.reply, msg.message_id),
                    (Type.Msg.image, file_path),
                ],
            )
        else:
            reply.send_private_msg(msg.user_id, messages=[(Type.Msg.image, file_path)])
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)


def register(context):
    context.command(context.CmdType.text, handle, "#md转图片", context.Permission.users)
