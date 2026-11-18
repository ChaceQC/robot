from __future__ import annotations

import requests

from robot_core.configuration.vmy import get_vmy_api_token
from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msg: Message) -> None:
    beauty_url = f"https://apii.52vmy.cn/api/img/tu/girl?token={get_vmy_api_token()}"
    resp = requests.get(url=beauty_url, verify=False)
    resp_json = resp.json()
    is_ok = resp_json["code"] == 200

    if msg.is_group:
        if is_ok:
            reply.send_group_msg(
                group_id=msg.group_id,
                messages=[
                    (Type.Msg.at, msg.user_id),
                    (Type.Msg.text, "\n"),
                    (Type.Msg.image, resp_json["url"]),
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
        if is_ok:
            reply.send_private_msg(user_id=msg.user_id, messages=[(Type.Msg.image, resp_json["url"])])
        else:
            reply.send_private_msg(user_id=msg.user_id, messages=[(Type.Msg.text, "获取失败")])


def register(context):
    context.command(context.CmdType.text, handle, "#随机美女图片", context.Permission.users)
