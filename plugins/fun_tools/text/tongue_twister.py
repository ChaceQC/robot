from __future__ import annotations

import requests

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msg: Message) -> None:
    try:
        resp = requests.get("https://api.suyanw.cn/api/rao.php", timeout=5)
        resp.raise_for_status()
        resp_json = resp.json()
    except requests.RequestException:
        resp_json = None

    data = (
        resp_json.get("data")
        if isinstance(resp_json, dict) and resp_json.get("code") == 1
        else None
    )
    message = "获取失败！"
    if isinstance(data, dict):
        title, text = data.get("title"), data.get("Msg")
        if isinstance(title, str) and title and isinstance(text, str) and text:
            message = f"{title}\n{text}"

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
    context.command(context.CmdType.text, handle, "#绕口令", context.Permission.users)
