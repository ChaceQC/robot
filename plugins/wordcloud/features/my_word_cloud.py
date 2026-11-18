from __future__ import annotations

from robot_napcat.message import Message

from plugins.wordcloud.services.generator import send_wordcloud


def handle(msg: Message) -> None:
    send_wordcloud(msg, count=2000, only_user=True)


def register(context):
    context.command(context.CmdType.text, handle, "#我的词云图", context.Permission.users)
