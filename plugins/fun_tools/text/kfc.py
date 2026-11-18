import requests

from robot_core.configuration.vmy import get_vmy_api_token
from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msgs: Message):
    url = f"https://apii.52vmy.cn/api/wl/yan/kfc?token={get_vmy_api_token()}"
    resp = requests.get(url, verify=False)
    resp_json = resp.json()
    if resp_json["code"] == 200:
        text = resp_json["content"]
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
