from __future__ import annotations

import threading
import time

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


MAX_TASK = 50
GAP_TIME = 300
task_list: dict[str, dict[str, str]] = {}
task_lock = threading.Lock()


def _release_task(group_id: str, user_id: str) -> None:
    global MAX_TASK
    with task_lock:
        tasks = task_list.get(group_id, {})
        if user_id in tasks:
            del tasks[user_id]
            MAX_TASK += 1
        if not tasks:
            task_list.pop(group_id, None)


def add_task(task_func, *args, **kwargs) -> None:
    thread = threading.Thread(
        target=task_func,
        args=args,
        kwargs=kwargs,
        daemon=True,
    )
    thread.start()


def to_locked_card(group_id: str, user_id: str) -> None:
    while True:
        try:
            with task_lock:
                card = task_list[group_id][user_id]
            now_card = reply.get_group_member_info(group_id=group_id, user_id=user_id)["member_name"]
            if now_card != card and not reply.set_group_card(group_id=group_id, user_id=user_id, card=card):
                raise RuntimeError("设置群名片失败")
        except Exception as exc:
            _release_task(group_id, user_id)
            reply.send_group_msg(
                group_id=group_id,
                messages=[
                    (Type.Msg.at, user_id),
                    (Type.Msg.text, f"\n固定群昵称失效: {exc}"),
                ],
            )
            break
        time.sleep(GAP_TIME)


def handle(msgs: Message) -> None:
    global MAX_TASK
    if not msgs.is_group:
        return
    msg_data = msgs.messages[0]["data"]["text"]
    card = msg_data.split("#固定群昵称 ", 1)[1]
    with task_lock:
        added = MAX_TASK > 0 and msgs.user_id not in task_list.get(msgs.group_id, {})
        if added:
            task_list.setdefault(msgs.group_id, {})[msgs.user_id] = card
            MAX_TASK -= 1
        remaining = MAX_TASK
    if added:
        try:
            add_task(to_locked_card, msgs.group_id, msgs.user_id)
        except Exception:
            _release_task(msgs.group_id, msgs.user_id)
            raise
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[
                (Type.Msg.at, msgs.user_id),
                (Type.Msg.text, f"\n已添加任务，剩余名额：{remaining}位。\n（机器人重启后将失效！）"),
            ],
        )
    else:
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[
                (Type.Msg.at, msgs.user_id),
                (Type.Msg.text, "\n当前任务列表已满！或存在任务！"),
            ],
        )


def register(context):
    context.command(context.CmdType.text, handle, "#固定群昵称 ", context.Permission.users)
