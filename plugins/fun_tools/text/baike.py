import requests

from robot_core.configuration.vmy import get_vmy_api_token
from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msgs: Message):
    query = "#百科 ".join(msgs.messages[0]["data"]["text"].split("#百科 ")[1:])
    resp = requests.get(
        url=f"https://apii.52vmy.cn/api/query/baike?token={get_vmy_api_token()}&word={query}",
        verify=False,
    )
    resp_json = resp.json()
    if resp_json["code"] == 200:
        messages = [
            (Type.Msg.text, "\n"),
            (Type.Msg.text, resp_json["data"]["text"]),
            (Type.Msg.text, "\n"),
            (Type.Msg.text, f"网址：{resp_json['data']['url']}"),
        ]
        if msgs.is_group:
            reply.send_group_msg(
                group_id=msgs.group_id,
                messages=[(Type.Msg.at, msgs.user_id), *messages],
            )
        else:
            reply.send_private_msg(user_id=msgs.user_id, messages=messages)
    else:
        if msgs.is_group:
            reply.send_group_msg(
                group_id=msgs.group_id,
                messages=[
                    (Type.Msg.at, msgs.user_id),
                    (Type.Msg.text, "\n获取百科失败！"),
                ],
            )
        else:
            reply.send_private_msg(user_id=msgs.user_id, messages=[(Type.Msg.text, "获取百科失败！")])


def register(context):
    context.command(context.CmdType.text, handle, "#百科 ", context.Permission.users)
