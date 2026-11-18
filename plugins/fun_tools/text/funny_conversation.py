from __future__ import annotations

import requests

from robot_core.configuration.vmy import get_vmy_api_token
from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msg: Message) -> None:
    url = f"https://apii.52vmy.cn/api/wl/yan/qpdh?token={get_vmy_api_token()}"
    resp = requests.get(url, verify=False)
    resp_json = resp.json()
    message = f"{resp_json['content']}" if resp_json["code"] == 200 else "获取失败！"

    if msg.is_group:
        reply.send_group_msg(
            group_id=msg.group_id,
            messages=[
                (Type.Msg.at, msg.user_id),
                (Type.Msg.text, "\n"),
                (Type.Msg.text, message),
            ],
        )
    else:
        reply.send_private_msg(user_id=msg.user_id, messages=[(Type.Msg.text, message)])


def register(context):
    context.command(context.CmdType.text, handle, "#逆天对话", context.Permission.users)
