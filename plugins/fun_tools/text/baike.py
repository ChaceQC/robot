import requests

from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply
from robot_napcat.message import Message


COMMAND = "#百科 "


def handle(msgs: Message):
    query = ""
    for segment in msgs.messages:
        if segment.get("type") == Type.Msg.text:
            text = str(segment.get("data", {}).get("text", "")).lstrip()
            if text.startswith(COMMAND):
                query = text[len(COMMAND):].strip()
                break

    pages = []
    if query:
        try:
            resp = requests.get(
                "https://zh.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": query,
                    "gsrnamespace": 0,
                    "gsrlimit": 1,
                    "prop": "extracts|info",
                    "exintro": 1,
                    "explaintext": 1,
                    "exchars": 600,
                    "inprop": "url",
                    "redirects": 1,
                    "variant": "zh-cn",
                    "format": "json",
                    "formatversion": 2,
                },
                headers={"User-Agent": "ChaceQC-Robot/0.1.0 (https://github.com/ChaceQC/robot)"},
                timeout=5,
            )
            resp.raise_for_status()
            pages = resp.json().get("query", {}).get("pages", [])
        except requests.RequestException:
            pages = []

    page = pages[0] if pages else {}
    extract, url = page.get("extract"), page.get("fullurl")
    if extract and url:
        messages = [
            (Type.Msg.text, "\n"),
            (Type.Msg.text, extract),
            (Type.Msg.text, "\n"),
            (Type.Msg.text, f"网址：{url}"),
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
    context.command(context.CmdType.text, handle, COMMAND, context.Permission.users)
