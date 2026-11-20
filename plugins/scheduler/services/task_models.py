from __future__ import annotations

import sched
import threading
import time
from _thread import RLock
from collections.abc import Callable
from datetime import datetime, time as ClockTime, timedelta
from enum import Enum
from typing import Any, cast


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
        daily_time: ClockTime | str | None = None,
        weekly_day: int | None = None,
        weekly_time: ClockTime | str | None = None,
        *,
        lock: RLock | None = None,
    ) -> None:
        self.task_id = task_id
        self.task_type = task_type
        self.function = function
        self.args = args
        self.kwargs = kwargs or {}
        self.interval_seconds = interval_seconds
        self.count = count
        self.daily_time = datetime.strptime(daily_time, "%H:%M:%S").time() if isinstance(daily_time, str) else daily_time
        self.weekly_day = weekly_day
        self.weekly_time = datetime.strptime(weekly_time, "%H:%M:%S").time() if isinstance(weekly_time, str) else weekly_time

        self.status = TaskStatus.ACTIVE
        self.executions = 0
        self.next_run: float | None = None
        self.event: sched.Event | None = None
        self._running = False
        self._lock = lock if lock is not None else RLock()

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
            target_time = cast(ClockTime, self.daily_time)
            target_dt = datetime.combine(now_dt.date(), target_time)
            if now_dt.time() > target_time:
                target_dt += timedelta(days=1)
            self.next_run = time.mktime(target_dt.timetuple())

        elif self.task_type == TaskType.WEEKLY:
            now_dt = datetime.now()
            target_time = cast(ClockTime, self.weekly_time)
            days_ahead = (int(self.weekly_day or 0) - now_dt.weekday()) % 7
            if days_ahead == 0 and now_dt.time() > target_time:
                days_ahead = 7
            target_date = now_dt.date() + timedelta(days=days_ahead)
            target_dt = datetime.combine(target_date, target_time)
            self.next_run = time.mktime(target_dt.timetuple())

    def cancel_event(self, scheduler: sched.scheduler) -> None:
        with self._lock:
            event = self.event
            self.event = None
            if event is not None:
                try:
                    scheduler.cancel(event)
                except ValueError:
                    pass

    def schedule(self, scheduler: sched.scheduler, stop_event: threading.Event | None = None) -> None:
        def execute() -> None:
            with self._lock:
                # A popped event can be invalidated by pause or deletion.
                if self.event is not event or (stop_event is not None and stop_event.is_set()):
                    return
                self.event = None
                self._running = True

            try:
                self.function(*self.args, **self.kwargs)
            except Exception as e:
                print(f"执行任务 {self.task_id} 时出错: {e}")

            with self._lock:
                self._running = False
                self.executions += 1
                if self.count is not None and self.executions >= self.count:
                    self.status = TaskStatus.COMPLETED
                elif self.status == TaskStatus.ACTIVE:
                    self.calculate_next_run()
                    self.schedule(scheduler, stop_event)

        with self._lock:
            if self.status != TaskStatus.ACTIVE or self._running or (stop_event is not None and stop_event.is_set()):
                return
            event = scheduler.enterabs(self.next_run, 1, execute)
            self.event = event

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "task_type": self.task_type.value,
            "function_name": self.function.__name__,
            "args": self.args,
            "kwargs": self.kwargs,
            "interval_seconds": self.interval_seconds,
            "count": self.count,
            "daily_time": self.daily_time.isoformat(timespec="seconds") if self.daily_time is not None else None,
            "weekly_day": self.weekly_day,
            "weekly_time": self.weekly_time.isoformat(timespec="seconds") if self.weekly_time is not None else None,
            "status": self.status.value,
            "executions": self.executions,
            "next_run": self.next_run,
        }

    @staticmethod
    def from_dict(
        task_dict: dict[str, Any], function_registry: dict[str, Callable], *, lock: RLock | None = None
    ) -> ScheduledTask:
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
            lock=lock,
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

