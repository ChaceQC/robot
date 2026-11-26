import requests

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msgs: Message):
    try:
        resp = requests.get("https://v1.apizero.cn/api/crazy-thursday", timeout=5)
        resp.raise_for_status()
        resp_json = resp.json()
    except requests.RequestException:
        resp_json = None

    data = (
        resp_json.get("data")
        if isinstance(resp_json, dict) and resp_json.get("code") == 0
        else None
    )
    text = data.get("text") if isinstance(data, dict) else None
    if isinstance(text, str) and text:
        if msgs.is_group:
            reply.send_group_msg(
                group_id=msgs.group_id,
                messages=[
                    (Type.Msg.at, msgs.user_id),
                    (Type.Msg.text, "\n"),
                    (Type.Msg.text, text),
                ],
            )
        else:
            reply.send_private_msg(user_id=msgs.user_id, messages=[(Type.Msg.text, text)])
    else:
        if msgs.is_group:
            reply.send_group_msg(
                group_id=msgs.group_id,
                messages=[
                    (Type.Msg.at, msgs.user_id),
                    (Type.Msg.text, "\n获取失败！"),
                ],
            )
        else:
            reply.send_private_msg(user_id=msgs.user_id, messages=[(Type.Msg.text, "获取失败！")])


def register(context):
    context.command(context.CmdType.text, handle, "#疯狂星期四", context.Permission.users)
