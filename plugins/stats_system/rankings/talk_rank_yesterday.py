from __future__ import annotations

import threading
from datetime import datetime, timedelta

from robot_napcat.message import Message
from plugins.stats_system.reports.talk_rank_report import talk_rank
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


rank_lock = threading.Lock()


def handle(msg: Message) -> None:
    if not msg.is_group:
        return
    with rank_lock:
        img_path = talk_rank(msg.group_id, date=(datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d"))
        reply.send_group_msg(
            msg.group_id,
            messages=[
                (Type.Msg.reply, msg.message_id),
                (Type.Msg.image, img_path),
            ],
        )


def register(context):
    context.command(context.CmdType.text, handle, "#昨日发言排行", context.Permission.users)
