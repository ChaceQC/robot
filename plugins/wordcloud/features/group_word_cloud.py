from __future__ import annotations

from robot_napcat.message import Message

from plugins.wordcloud.services.generator import send_wordcloud


def handle(msg: Message) -> None:
    send_wordcloud(msg, count=1500)


def register(context):
    context.command(context.CmdType.text, handle, "#群词云图", context.Permission.users)
