from __future__ import annotations

import copy
import re
from collections.abc import Callable

from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply
from robot_napcat.message import Message
from plugins.scheduler.features.menu import show_menu
from plugins.scheduler.services import delivery
from plugins.scheduler.services.message_formatter import format_messages
from plugins.scheduler.services.task_scheduler import TaskScheduler


class SchedulerController:
    PRE_COMMAND = "#定时消息"

    class TaskTypes:
        Interval = 1
        Daily = 2
        Weekly = 3

    def __init__(self) -> None:
        self.scheduler = TaskScheduler()
        self.scheduler.register_function(delivery.to_user)
        self.scheduler.register_function(delivery.to_group)
        self.scheduler.register_function(delivery.to_users)
        self.scheduler.register_function(delivery.to_groups)
        self.scheduler.load_tasks()
        self.scheduler.start()

    def set_task(self, task_type: int, func: Callable, args: tuple, set_time: str, set_times: int) -> None:
        if task_type == self.TaskTypes.Interval:
            self.scheduler.add_interval_task(func, args, interval_seconds=int(set_time), count=set_times)
        elif task_type == self.TaskTypes.Daily:
            self.scheduler.add_daily_task(func, args, daily_time=set_time, count=set_times)
        elif task_type == self.TaskTypes.Weekly:
            week_day = int(set_time.split(" ")[0])
            week_time = set_time.split(" ")[1]
            self.scheduler.add_weekly_task(func, args, weekly_day=week_day, weekly_time=week_time, count=set_times)

    def add_to_user(self, task_type: int, set_time: str, set_times: int, user_id: str, messages: list[dict]) -> None:
        func = self.scheduler.function_registry[list(self.scheduler.function_registry.keys())[0]]
        self.set_task(task_type, func, (user_id, format_messages(messages)), set_time, set_times)

    def add_to_group(self, task_type: int, set_time: str, set_times: int, group_id: str, messages: list[dict]) -> None:
        func = self.scheduler.function_registry[list(self.scheduler.function_registry.keys())[1]]
        self.set_task(task_type, func, (group_id, format_messages(messages)), set_time, set_times)

    def add_to_users(self, task_type: int, set_time: str, set_times: int, user_ids: list[str], messages: list[dict]) -> None:
        func = self.scheduler.function_registry[list(self.scheduler.function_registry.keys())[2]]
        self.set_task(task_type, func, (user_ids, format_messages(messages)), set_time, set_times)

    def add_to_groups(self, task_type: int, set_time: str, set_times: int, group_ids: list[str], messages: list[dict]) -> None:
        func = self.scheduler.function_registry[list(self.scheduler.function_registry.keys())[3]]
        self.set_task(task_type, func, (group_ids, format_messages(messages)), set_time, set_times)

    def to_open(self, msgs: Message) -> None:
        text = msgs.messages[0]["data"]["text"].strip()
        cmd_list = text.split(" ")

        if text == self.PRE_COMMAND:
            show_menu(msgs)
            return

        flag = True

        if cmd_list[1] == "添加":
            flag = self._add_task_from_command(cmd_list, msgs)
        elif cmd_list[1] == "删除":
            flag = self.scheduler.remove_task(int(cmd_list[2]))
        elif cmd_list[1] == "暂停":
            flag = self.scheduler.pause_task(int(cmd_list[2]))
        elif cmd_list[1] == "恢复":
            flag = self.scheduler.resume_task(int(cmd_list[2]))
        elif cmd_list[1] == "查看任务列表":
            self._send_text(msgs, self.scheduler.list_tasks(), at=True)
            return
        elif cmd_list[1] == "查看任务详细":
            self._send_task_detail(msgs, int(cmd_list[2]))
            return
        elif cmd_list[1] == "清空已完成任务":
            self.scheduler.remove_all_completed_task()
        else:
            flag = False

        self._send_text(msgs, "操作成功！" if flag else "命令错误！", at=msgs.is_group)

    def _send_task_detail(self, msgs: Message, task_id: int) -> None:
        detail, messages = self.scheduler.show_detail(task_id)
        flag = messages is not None
        send_list = [(Type.Msg.text, detail)]
        if flag:
            send_list.extend(messages)
        if msgs.is_group:
            send_list.insert(0, (Type.Msg.text, "\n"))
            send_list.insert(0, (Type.Msg.at, msgs.user_id))
            reply.send_group_msg(group_id=msgs.group_id, messages=send_list)
        else:
            reply.send_private_msg(user_id=msgs.user_id, messages=send_list)

    def _add_task_from_command(self, cmd_list: list[str], msgs: Message) -> bool:
        try:
            if cmd_list[2] in {"1", "2"}:
                return self._add_single_target_task(cmd_list, msgs)
            if cmd_list[2] in {"3", "4"}:
                return self._add_multi_target_task(cmd_list, msgs)
            return False
        except Exception:
            return False

    @staticmethod
    def _message_with_text(msgs: Message, text: str) -> Message:
        msg = copy.deepcopy(msgs)
        msg.messages[0]["data"]["text"] = text
        return msg

    def _add_single_target_task(self, cmd_list: list[str], msgs: Message) -> bool:
        if cmd_list[3] in {"1", "2"}:
            set_time = cmd_list[4]
            set_times = int(cmd_list[5])
            target_id = cmd_list[6]
            text = " ".join(cmd_list[7:])
            msg = self._message_with_text(msgs, text)
            if cmd_list[2] == "1":
                self.add_to_user(int(cmd_list[3]), set_time, set_times, target_id, msg.messages)
            else:
                self.add_to_group(int(cmd_list[3]), set_time, set_times, target_id, msg.messages)
            return True
        if cmd_list[3] == "3":
            set_time = f"{int(cmd_list[4])} {cmd_list[5]}"
            set_times = int(cmd_list[6])
            target_id = cmd_list[7]
            text = " ".join(cmd_list[8:])
            msg = self._message_with_text(msgs, text)
            if cmd_list[2] == "1":
                self.add_to_user(int(cmd_list[3]), set_time, set_times, target_id, msg.messages)
            else:
                self.add_to_group(int(cmd_list[3]), set_time, set_times, target_id, msg.messages)
            return True
        return False

    def _add_multi_target_task(self, cmd_list: list[str], msgs: Message) -> bool:
        if cmd_list[3] in {"1", "2"}:
            set_time = cmd_list[4]
            set_times = int(cmd_list[5])
            target_ids = cmd_list[6].split(",")
            if any(not re.match(r"^\d+$", target_id) for target_id in target_ids):
                return False
            text = " ".join(cmd_list[7:])
            msg = self._message_with_text(msgs, text)
            if cmd_list[2] == "3":
                self.add_to_users(int(cmd_list[3]), set_time, set_times, target_ids, msg.messages)
            else:
                self.add_to_groups(int(cmd_list[3]), set_time, set_times, target_ids, msg.messages)
            return True
        if cmd_list[3] == "3":
            set_time = f"{int(cmd_list[4])} {cmd_list[5]}"
            set_times = int(cmd_list[6])
            target_ids = cmd_list[7].split(",")
            if any(not re.match(r"^\d+$", target_id) for target_id in target_ids):
                return False
            text = " ".join(cmd_list[8:])
            msg = self._message_with_text(msgs, text)
            if cmd_list[2] == "3":
                self.add_to_users(int(cmd_list[3]), set_time, set_times, target_ids, msg.messages)
            else:
                self.add_to_groups(int(cmd_list[3]), set_time, set_times, target_ids, msg.messages)
            return True
        return False

    @staticmethod
    def _send_text(msgs: Message, text: str, *, at: bool = False) -> None:
        if msgs.is_group:
            messages = [(Type.Msg.text, "\n"), (Type.Msg.text, text)]
            if at:
                messages.insert(0, (Type.Msg.at, msgs.user_id))
            reply.send_group_msg(group_id=msgs.group_id, messages=messages)
        else:
            reply.send_private_msg(user_id=msgs.user_id, messages=[(Type.Msg.text, text)])

