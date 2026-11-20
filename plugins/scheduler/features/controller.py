from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import time
from typing import TYPE_CHECKING

from plugins.scheduler.features.menu import SCHEDULER_MENU
from plugins.scheduler.services.message_formatter import format_messages
from plugins.scheduler.services.task_presenter import format_task_list
from robot_core.foundation.types import Type

if TYPE_CHECKING:
    from plugins.scheduler.services.task_scheduler import TaskScheduler
    from robot_napcat.message import Message
    from robot_napcat.reply import Reply


class SchedulerController:
    PRE_COMMAND = "#定时消息"

    def __init__(self, scheduler: TaskScheduler, reply: Reply) -> None:
        self.scheduler = scheduler
        self.reply = reply

    def to_open(self, msgs: Message) -> None:
        segments = msgs.messages
        text = segments[0]["data"]["text"] if segments and segments[0]["type"] == Type.Msg.text else ""
        parts = text.split(maxsplit=2)
        if not parts or parts[0] != self.PRE_COMMAND:
            self._send_text(msgs, "命令错误！")
            return
        if len(parts) == 1:
            self._send_text(msgs, SCHEDULER_MENU)
            return

        action = parts[1]
        arguments = parts[2] if len(parts) == 3 else ""
        success = False
        if action == "添加":
            success = self._add_task_from_command(arguments, segments)
        elif action == "查看任务列表" and not arguments:
            self._send_text(msgs, format_task_list(self.scheduler.list_tasks()))
            return
        elif action == "清空已完成任务" and not arguments:
            success = self.scheduler.remove_all_completed_task()
        elif action in {"删除", "暂停", "恢复", "查看任务详细"} and re.fullmatch(r"[0-9]+", arguments.strip()):
            try:
                task_id = int(arguments)
            except ValueError:
                pass
            else:
                if action == "查看任务详细":
                    detail, messages = self.scheduler.show_detail(task_id)
                    self._send_text(msgs, detail, messages or ())
                    return
                operations = {
                    "删除": self.scheduler.remove_task,
                    "暂停": self.scheduler.pause_task,
                    "恢复": self.scheduler.resume_task,
                }
                success = operations[action](task_id)

        self._send_text(msgs, "操作成功！" if success else "命令错误！")

    def _add_task_from_command(self, arguments: str, segments: list[dict]) -> bool:
        try:
            target_type, schedule, parameters = arguments.split(maxsplit=2)
            if schedule == "3":
                weekday_text, parameters = parameters.split(maxsplit=1)
                weekday = int(weekday_text)
                if not 1 <= weekday <= 7:
                    return False

            time_text, count_text, target_and_body = parameters.split(maxsplit=2)
            count = int(count_text)
            if count <= 0:
                return False

            if schedule == "1":
                interval = int(time_text)
                if interval <= 0:
                    return False
            elif schedule in {"2", "3"}:
                if not re.fullmatch(r"[0-9]{2}:[0-9]{2}:[0-9]{2}", time_text):
                    return False
                when = time.fromisoformat(time_text)
            else:
                return False
        except ValueError:
            return False

        function = {"1": "to_user", "2": "to_group", "3": "to_users", "4": "to_groups"}.get(target_type)
        if function is None:
            return False
        target_text, *body = re.split(r"\s", target_and_body, maxsplit=1)
        multiple = target_type in {"3", "4"}
        targets = target_text.split(",") if multiple else [target_text]
        if not all(re.fullmatch(r"[0-9]+", target) for target in targets):
            return False

        first, *rest = segments
        first = {**first, "data": {**first["data"], "text": body[0] if body else ""}}
        try:
            messages = format_messages([first, *rest])
        except OSError:
            return False
        args = (targets if multiple else target_text, messages)

        if schedule == "1":
            task_id = self.scheduler.add_interval_task(function=function, args=args, interval_seconds=interval, count=count)
        elif schedule == "2":
            task_id = self.scheduler.add_daily_task(function=function, args=args, daily_time=when, count=count)
        else:
            task_id = self.scheduler.add_weekly_task(function=function, args=args, weekly_day=weekday, weekly_time=when, count=count)
        return task_id is not None

    def _send_text(self, msgs: Message, text: str, extra_messages: Iterable[tuple[str, str]] = ()) -> None:
        messages = [(Type.Msg.text, text), *extra_messages]
        if msgs.is_group:
            messages = [(Type.Msg.at, msgs.user_id), (Type.Msg.text, "\n"), *messages]
            self.reply.send_group_msg(group_id=msgs.group_id, messages=messages)
        else:
            self.reply.send_private_msg(user_id=msgs.user_id, messages=messages)
