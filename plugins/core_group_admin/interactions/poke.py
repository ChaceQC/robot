from __future__ import annotations

import re
import time

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msgs: Message) -> None:
    if not msgs.is_group:
        return

    send_qq = ""
    send_times = 0
    pattern = r"^#戳他(\d+)次$"
    for msg in msgs.messages:
        if msg["type"] == Type.Msg.at:
            send_qq = str(msg["data"]["qq"])
        elif msg["type"] == Type.Msg.text:
            match = re.match(pattern, msg["data"]["text"])
            if match:
                send_times = int(match.group(1))

    if send_qq and send_times > 0:
        for _ in range(send_times):
            reply.group_poke(group_id=msgs.group_id, user_id=send_qq)
            time.sleep(0.5)


def register(context):
    context.command(context.CmdType.text, handle, "#戳他", context.Permission.admin)
