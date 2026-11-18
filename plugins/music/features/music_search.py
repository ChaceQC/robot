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
    temp = text.split("#点歌")
    if len(temp) != 2:
        return
    music_name = temp[1].strip()
    if not music_name:
        return

    url = f"https://apii.52vmy.cn/api/music/qq?token={get_vmy_api_token()}&word={music_name}&max=20"
    search_list.setdefault(msg.group_id, {})[msg.user_id] = music_name
    resp = requests.get(url, verify=False)
    reply.send_group_msg(
        msg.group_id,
        messages=[
            (Type.Msg.reply, msg.message_id),
            (Type.Msg.text, resp.text),
            (Type.Msg.text, "\n\n发送：#选歌+序号，来选歌\n"),
        ],
    )


def register(context):
    context.command(context.CmdType.text, handle, "#点歌", context.Permission.users)
