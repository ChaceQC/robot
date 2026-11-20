from __future__ import annotations

import time
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from enum import Enum
from typing import Any


class TaskType(Enum):
    INTERVAL = 1
    DAILY = 2
    WEEKLY = 3


class TaskStatus(Enum):
    ACTIVE = 1
    PAUSED = 2
    COMPLETED = 3


class ScheduledTask:
    def __init__(
        self,
        task_id: int,
        task_type: TaskType,
        function: Callable,
        args: tuple = (),
        kwargs: dict[str, Any] | None = None,
        interval_seconds: int | None = None,
        count: int | None = None,
        daily_time: str | None = None,
        weekly_day: int | None = None,
        weekly_time: str | None = None,
    ) -> None:
        self.task_id = task_id
        self.task_type = task_type
        self.function = function
        self.args = args
        self.kwargs = kwargs or {}
        self.interval_seconds = interval_seconds
        self.count = count
        self.daily_time = daily_time
        self.weekly_day = weekly_day
        self.weekly_time = weekly_time

        self.status = TaskStatus.ACTIVE
        self.executions = 0
        self.next_run: float | None = None
        self.event = None
        self._lock = threading.RLock()

        self.calculate_next_run()

    def calculate_next_run(self) -> None:
        now = time.time()

        if self.task_type == TaskType.INTERVAL:
            if self.executions > 0:
                self.next_run = now + int(self.interval_seconds or 0)
            else:
                self.next_run = now + 1

        elif self.task_type == TaskType.DAILY:
            now_dt = datetime.now()
            target_time = datetime.strptime(str(self.daily_time), "%H:%M:%S").time()
            target_dt = datetime.combine(now_dt.date(), target_time)
            if now_dt.time() > target_time:
                target_dt += timedelta(days=1)
            self.next_run = time.mktime(target_dt.timetuple())

        elif self.task_type == TaskType.WEEKLY:
            now_dt = datetime.now()
            target_time = datetime.strptime(str(self.weekly_time), "%H:%M:%S").time()
            days_ahead = (int(self.weekly_day or 0) - now_dt.weekday()) % 7
            if days_ahead == 0 and now_dt.time() > target_time:
                days_ahead = 7
            target_date = now_dt.date() + timedelta(days=days_ahead)
            target_dt = datetime.combine(target_date, target_time)
            self.next_run = time.mktime(target_dt.timetuple())

    def execute(self, scheduler, stop_event: threading.Event | None = None) -> None:
        with self._lock:
            if self.status != TaskStatus.ACTIVE or (stop_event is not None and stop_event.is_set()):
                return

        try:
            self.function(*self.args, **self.kwargs)
        except Exception as e:
            print(f"执行任务 {self.task_id} 时出错: {e}")

        with self._lock:
            self.executions += 1
            if self.count is not None and self.executions >= self.count:
                self.status = TaskStatus.COMPLETED
                return
            if self.status == TaskStatus.ACTIVE:
                self.calculate_next_run()
                self.schedule(scheduler, stop_event)

    def cancel(self, scheduler) -> None:
        with self._lock:
            self.status = TaskStatus.COMPLETED
            if self.event is not None:
                try:
                    scheduler.cancel(self.event)
                except ValueError:
                    pass

    def schedule(self, scheduler, stop_event: threading.Event | None = None) -> None:
        with self._lock:
            if self.status != TaskStatus.ACTIVE or (stop_event is not None and stop_event.is_set()):
                return
            self.event = scheduler.enterabs(self.next_run, 1, self.execute, (scheduler, stop_event))

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "task_type": self.task_type.value,
            "function_name": self.function.__name__,
            "args": self.args,
            "kwargs": self.kwargs,
            "interval_seconds": self.interval_seconds,
            "count": self.count,
            "daily_time": self.daily_time,
            "weekly_day": self.weekly_day,
            "weekly_time": self.weekly_time,
            "status": self.status.value,
            "executions": self.executions,
            "next_run": self.next_run,
        }

    @staticmethod
    def from_dict(task_dict: dict[str, Any], function_registry: dict[str, Callable]) -> ScheduledTask:
        function_name = task_dict["function_name"]
        if function_name not in function_registry:
            raise ValueError(f"函数 {function_name} 在注册表中未找到")

        task = ScheduledTask(
            task_dict["task_id"],
            TaskType(task_dict["task_type"]),
            function_registry[function_name],
            tuple(task_dict["args"]),
            task_dict["kwargs"],
            task_dict["interval_seconds"],
            task_dict["count"],
            task_dict["daily_time"],
            task_dict["weekly_day"],
            task_dict["weekly_time"],
        )
        task.status = TaskStatus(task_dict["status"])
        task.executions = task_dict["executions"]
        next_run = task_dict.get("next_run")
        now = time.time()
        if isinstance(next_run, (int, float)) and next_run > now:
            task.next_run = float(next_run)
        elif task.task_type == TaskType.INTERVAL:
            # Older snapshots have no next_run. Skip missed runs instead of
            # treating every restored interval task as a newly created task.
            task.next_run = now + int(task.interval_seconds or 0)
        else:
            task.calculate_next_run()
        return task

