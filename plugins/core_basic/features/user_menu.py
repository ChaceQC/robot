import os
from pathlib import Path

from robot_napcat.message import Message
from plugins.core_system_info.reports.selenium_renderer import generate_image_with_selenium
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply

RESOURCE_DIR = Path(__file__).resolve().parents[1] / "resources"


def handle(msgs: Message):
    img_path = os.path.join("files", "user_menu.png")
    generate_image_with_selenium(str(RESOURCE_DIR / "user_menu.html"), img_path)
    messages = [(Type.Msg.image, os.path.abspath(img_path))]
    if msgs.is_group:
        reply.send_group_msg(group_id=msgs.group_id, messages=messages)
    else:
        reply.send_private_msg(user_id=msgs.user_id, messages=messages)


def register(context):
    context.command(context.CmdType.text, handle, "#用户菜单", context.Permission.users)
