from __future__ import annotations

from base64 import b64encode

import requests

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msg: Message) -> None:
    image_file = None
    try:
        response = requests.get(
            "https://wallhaven.cc/api/v1/search",
            params={
                "categories": "100",
                "purity": "100",
                "resolutions": "1920x1080",
                "sorting": "random",
            },
            timeout=10,
        )
        response.raise_for_status()
        match response.json():
            case {"data": [{"path": str(path)}, *_]}:
                image = requests.get(path, timeout=10)
                image.raise_for_status()
                if image.headers.get("Content-Type", "").startswith("image/") and image.content:
                    image_file = "base64://" + b64encode(image.content).decode("ascii")
    except requests.RequestException:
        pass

    if msg.is_group:
        if image_file:
            reply.send_group_msg(
                group_id=msg.group_id,
                messages=[
                    (Type.Msg.at, msg.user_id),
                    (Type.Msg.text, "\n"),
                    (Type.Msg.image, image_file),
                ],
            )
        else:
            reply.send_group_msg(
                group_id=msg.group_id,
                messages=[
                    (Type.Msg.at, msg.user_id),
                    (Type.Msg.text, "\n获取失败"),
                ],
            )
    else:
        if image_file:
            reply.send_private_msg(user_id=msg.user_id, messages=[(Type.Msg.image, image_file)])
        else:
            reply.send_private_msg(user_id=msg.user_id, messages=[(Type.Msg.text, "获取失败")])


def register(context):
    context.command(context.CmdType.text, handle, "#壁纸", context.Permission.users)
