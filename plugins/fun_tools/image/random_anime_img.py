import requests

from robot_core.configuration.vmy import get_vmy_api_token
from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msgs: Message):
    url = f"https://apii.52vmy.cn/api/img/tu/man?token={get_vmy_api_token()}"
    resp = requests.get(url, verify=False)
    resp_json = resp.json()
    if resp_json["code"] == 200:
        img_url = resp_json["url"]
        if msgs.is_group:
            reply.send_group_msg(
                group_id=msgs.group_id,
                messages=[
                    (Type.Msg.at, msgs.user_id),
                    (Type.Msg.text, "\n"),
                    (Type.Msg.image, img_url),
                ],
            )
        else:
            reply.send_private_msg(user_id=msgs.user_id, messages=[(Type.Msg.image, img_url)])
    else:
        if msgs.is_group:
            reply.send_group_msg(
                group_id=msgs.group_id,
                messages=[
                    (Type.Msg.at, msgs.user_id),
                    (Type.Msg.text, "\n获取图片失败！"),
                ],
            )
        else:
            reply.send_private_msg(user_id=msgs.user_id, messages=[(Type.Msg.text, "获取图片失败！")])


def register(context):
    context.command(context.CmdType.text, handle, "#随机动漫图片", context.Permission.users)
