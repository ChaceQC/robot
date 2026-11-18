from __future__ import annotations

import requests

from robot_core.configuration.vmy import get_vmy_api_token
from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply

from plugins.music.services.state import search_list


def handle(msg: Message) -> None:
    if not msg.is_group:
        return
    if msg.message_len != 1 or msg.messages[0]["type"] != Type.Msg.text:
        return

    text = msg.messages[0]["data"]["text"]
    temp = text.split("#选歌")
    if len(temp) != 2:
        return
    music_id = temp[1].strip()
    if not music_id.isdigit():
        reply.send_group_msg(
            msg.group_id,
            messages=[
                (Type.Msg.reply, msg.message_id),
                (Type.Msg.text, "输入格式错误！"),
            ],
        )
        return

    if not search_list.get(msg.group_id, {}).get(msg.user_id, {}):
        reply.send_group_msg(
            msg.group_id,
            messages=[
                (Type.Msg.reply, msg.message_id),
                (Type.Msg.text, "请先发送#点歌xxx，来搜索歌曲！"),
            ],
        )
        return

    if not 0 < int(music_id) <= 20:
        reply.send_group_msg(
            msg.group_id,
            messages=[
                (Type.Msg.reply, msg.message_id),
                (Type.Msg.text, "请输入正确的序号！"),
            ],
        )
        return

    music_name = search_list[msg.group_id][msg.user_id]
    url = (
        "https://apii.52vmy.cn/api/music/qq?"
        f"token={get_vmy_api_token()}&word={music_name}&n={music_id}&yz=flac&qq=3029656277&max=20"
    )
    resp = requests.get(url, verify=False)
    resp_json = resp.json()["data"]
    data = {
        "type": "custom",
        "url": f"https://y.qq.com/n/ryqq/songDetail/{resp_json['songid']}",
        "audio": resp_json["url"],
        "title": f"{resp_json['song']}-{resp_json['singer']}",
        "image": resp_json["picture"],
        "content": "[Bot] Entertainment",
    }
    search_list[msg.group_id].pop(msg.user_id)
    reply.send_group_msg(msg.group_id, messages=[(Type.Msg.music, data)])


def register(context):
    context.command(context.CmdType.text, handle, "#选歌", context.Permission.users)
