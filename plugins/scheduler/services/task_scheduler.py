from __future__ import annotations

import sched
import threading
import time
from collections.abc import Callable
from datetime import time as ClockTime

from plugins.scheduler.services.delivery import SchedulerDelivery
from plugins.scheduler.services.task_models import ScheduledTask, TaskStatus, TaskType
from plugins.scheduler.services.task_persistence import SchedulerStateStore
from plugins.scheduler.services.task_presenter import TaskSummary, format_task_detail, format_task_schedule
from robot_core.persistence.storage import SQLiteStorage
from robot_napcat.reply import Reply


class TaskScheduler:
    def __init__(self, storage: SQLiteStorage, reply: Reply) -> None:
        self.scheduler = sched.scheduler(time.time, time.sleep)
        self.tasks: dict[int, ScheduledTask] = {}
        self.next_id = 1
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        delivery = SchedulerDelivery(reply)
        self.function_registry: dict[str, Callable] = {
            func.__name__: func for func in (delivery.to_user, delivery.to_group, delivery.to_users, delivery.to_groups)
        }
        self.state_store = SchedulerStateStore(storage)

    def register_function(self, func: Callable) -> None:
        with self._lock:
            self.function_registry[func.__name__] = func

    def add_interval_task(
        self, function: str | Callable, args: tuple = (), kwargs: dict | None = None,
        interval_seconds: int = 60, count: int | None = None,
    ) -> int | None:
        return self._create_task(TaskType.INTERVAL, function, args, kwargs, interval_seconds=interval_seconds, count=count)

    def add_daily_task(
        self, function: str | Callable, args: tuple = (), kwargs: dict | None = None,
        daily_time: ClockTime | str = "00:00:00", count: int | None = None,
    ) -> int | None:
        return self._create_task(TaskType.DAILY, function, args, kwargs, count=count, daily_time=daily_time)

    def add_weekly_task(
        self,
        function: str | Callable,
        args: tuple = (),
        kwargs: dict | None = None,
        weekly_day: int = 1,
        weekly_time: ClockTime | str = "00:00:00",
        count: int | None = None,
    ) -> int | None:
        return self._create_task(TaskType.WEEKLY, function, args, kwargs, count=count, weekly_day=weekly_day - 1, weekly_time=weekly_time)

    def _create_task(
        self,
        task_type: TaskType,
        function: str | Callable,
        args: tuple,
        kwargs: dict | None,
        *,
        interval_seconds: int | None = None,
        count: int | None = None,
        daily_time: ClockTime | str | None = None,
        weekly_day: int | None = None,
        weekly_time: ClockTime | str | None = None,
    ) -> int | None:
        with self._lock:
            if self._stop_event.is_set():
                return None
            if isinstance(function, str):
                function = self.function_registry[function]
            task_id = self.next_id
            task = ScheduledTask(
                task_id, task_type, function, args, kwargs, interval_seconds, count, daily_time, weekly_day, weekly_time,
                lock=self._lock,
            )
            self.next_id += 1
            self.tasks[task_id] = task
            task.schedule(self.scheduler, self._stop_event)
            self.save_tasks()
            return task_id

    def remove_task(self, task_id: int) -> bool:
        with self._lock:
            if self._stop_event.is_set():
                return False
            task = self.tasks.pop(task_id, None)
            if task is None:
                return False
            task.status = TaskStatus.COMPLETED
            task.cancel_event(self.scheduler)
            self.save_tasks()
            return True

    def pause_task(self, task_id: int) -> bool:
        with self._lock:
            task = self.tasks.get(task_id)
            if self._stop_event.is_set() or task is None or task.status != TaskStatus.ACTIVE:
                return False
            task.status = TaskStatus.PAUSED
            task.cancel_event(self.scheduler)
            self.save_tasks()
            return True

    def resume_task(self, task_id: int) -> bool:
        with self._lock:
            task = self.tasks.get(task_id)
            if self._stop_event.is_set() or task is None or task.status != TaskStatus.PAUSED:
                return False
            task.status = TaskStatus.ACTIVE
            task.calculate_next_run()
            task.schedule(self.scheduler, self._stop_event)
            self.save_tasks()
            return True

    def remove_all_completed_task(self) -> bool:
        with self._lock:
            if self._stop_event.is_set():
                return False
            self.tasks = {task_id: task for task_id, task in self.tasks.items() if task.status != TaskStatus.COMPLETED}
            self.save_tasks()
            return True

    def start(self) -> None:
        with self._lock:
            if self.thread is not None:
                return
            self._stop_event.clear()
            # The periodic save does not consume a business task ID.
            saver = ScheduledTask(0, TaskType.INTERVAL, self.save_tasks, interval_seconds=10, lock=self._lock)
            saver.schedule(self.scheduler, self._stop_event)
            self.thread = threading.Thread(target=self._run_scheduler, daemon=True)
            self.thread.start()

    def _run_scheduler(self) -> None:
        while not self._stop_event.is_set():
            delay = None
            try:
                delay = self.scheduler.run(blocking=False)
            except Exception as e:
                print(f"调度器错误: {e}")
            self._stop_event.wait(1 if delay is None else min(delay, 1))

    def stop(self) -> None:
        with self._lock:
            self._stop_event.set()
            thread = self.thread
            if thread is None:
                return
        thread.join()
        with self._lock:
            self.thread = None
            for event in self.scheduler.queue:
                self.scheduler.cancel(event)
            self.save_tasks()

    def save_tasks(self, filename=None) -> None:
        with self._lock:
            self.state_store.save(self.next_id, self.tasks)

    def load_tasks(self, filename=None) -> None:
        with self._lock:
            tasks_data = self.state_store.load()
            if not tasks_data:
                return

            self.next_id = max(1, int(tasks_data[0]))

            for task_data in tasks_data[1:]:
                try:
                    if task_data["task_id"] == 0:
                        continue
                    task = ScheduledTask.from_dict(task_data, self.function_registry, lock=self._lock)
                    self.tasks[task.task_id] = task
                    if task.status == TaskStatus.ACTIVE:
                        task.schedule(self.scheduler, self._stop_event)
                    if task.task_id >= self.next_id:
                        self.next_id = task.task_id + 1
                except Exception as e:
                    print(f"加载任务错误: {e}")

    def list_tasks(self) -> tuple[TaskSummary, ...]:
        with self._lock:
            return tuple(
                TaskSummary(task.task_id, format_task_schedule(task), task.status.name, task.executions, task.count, task.next_run)
                for task in self.tasks.values()
            )

    def show_detail(self, task_id: int):
        with self._lock:
            return format_task_detail(self.tasks, task_id)

    def list_functions(self) -> None:
        if not self.function_registry:
            print("没有已注册的函数。")
            return

        print("\n已注册的函数:")
        print("-" * 40)
        for i, (name, func) in enumerate(self.function_registry.items(), 1):
            print(f"{i}. {name}")
        print()
