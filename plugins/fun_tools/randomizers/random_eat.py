import requests

from robot_core.configuration.vmy import get_vmy_api_token
from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msgs: Message):
    token = get_vmy_api_token()
    url = f"https://apii.52vmy.cn/api/wl/yule/eat?token={token}"
    resp = requests.get(url, verify=False)
    resp_json = resp.json()
    if resp_json["code"] != 200:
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
        return

    name = f"美食：{resp_json['data']['name']}"
    area = f"特色：{resp_json['data']['area']}"
    try:
        get_img_url = (
            "https://apii.52vmy.cn/api/img/soutu/baidu?"
            f"token={token}&word={resp_json['data']['name']}"
        )
        img_resp = requests.post(url=get_img_url, verify=False)
        img_url = img_resp.json()["data"]["url"]
    except requests.exceptions.JSONDecodeError:
        img_url = ""

    messages = [
        (Type.Msg.text, name),
        (Type.Msg.text, "\n"),
        (Type.Msg.text, area),
    ]
    if img_url:
        messages.extend([(Type.Msg.text, "\n"), (Type.Msg.image, img_url)])
    if msgs.is_group:
        reply.send_group_msg(group_id=msgs.group_id, messages=[(Type.Msg.at, msgs.user_id), (Type.Msg.text, "\n"), *messages])
    else:
        reply.send_private_msg(user_id=msgs.user_id, messages=messages)


def register(context):
    context.command(context.CmdType.text, handle, "#今天吃什么", context.Permission.users)
