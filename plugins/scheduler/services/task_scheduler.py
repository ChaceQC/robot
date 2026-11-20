from __future__ import annotations

import sched
import threading
import time
from collections.abc import Callable

from plugins.scheduler.services.task_models import ScheduledTask, TaskStatus, TaskType
from plugins.scheduler.services.task_persistence import SchedulerStateStore
from plugins.scheduler.services.task_presenter import format_task_detail, format_task_list


class TaskScheduler:
    def __init__(self) -> None:
        self.scheduler = sched.scheduler(time.time, time.sleep)
        self.tasks: dict[int, ScheduledTask] = {}
        self.next_id = 1
        self._stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.function_registry: dict[str, Callable] = {}
        self.state_store = SchedulerStateStore()

    def register_function(self, func: Callable) -> None:
        self.function_registry[func.__name__] = func

    def add_interval_task(self, function: Callable, args: tuple = (), kwargs: dict | None = None, interval_seconds: int = 60, count: int | None = None) -> int:
        task = self._create_task(TaskType.INTERVAL, function, args, kwargs, interval_seconds=interval_seconds, count=count)
        return task.task_id

    def add_daily_task(self, function: Callable, args: tuple = (), kwargs: dict | None = None, daily_time: str = "00:00:00", count: int | None = None) -> int:
        task = self._create_task(TaskType.DAILY, function, args, kwargs, count=count, daily_time=daily_time)
        return task.task_id

    def add_weekly_task(
        self,
        function: Callable,
        args: tuple = (),
        kwargs: dict | None = None,
        weekly_day: int = 1,
        weekly_time: str = "00:00:00",
        count: int | None = None,
    ) -> int:
        task = self._create_task(TaskType.WEEKLY, function, args, kwargs, count=count, weekly_day=weekly_day - 1, weekly_time=weekly_time)
        return task.task_id

    def _create_task(
        self,
        task_type: TaskType,
        function: Callable,
        args: tuple,
        kwargs: dict | None,
        *,
        interval_seconds: int | None = None,
        count: int | None = None,
        daily_time: str | None = None,
        weekly_day: int | None = None,
        weekly_time: str | None = None,
    ) -> ScheduledTask:
        task_id = self.next_id
        self.next_id += 1
        task = ScheduledTask(task_id, task_type, function, args, kwargs, interval_seconds, count, daily_time, weekly_day, weekly_time)
        self.tasks[task_id] = task
        task.schedule(self.scheduler, self._stop_event)
        self.save_tasks()
        return task

    def remove_task(self, task_id: int) -> bool:
        if task_id not in self.tasks:
            return False
        self.tasks[task_id].cancel(self.scheduler)
        del self.tasks[task_id]
        self.save_tasks()
        return True

    def pause_task(self, task_id: int) -> bool:
        if task_id not in self.tasks:
            return False
        task = self.tasks[task_id]
        if task.status != TaskStatus.ACTIVE:
            return False
        task.status = TaskStatus.PAUSED
        self._cancel_task_event(task)
        self.save_tasks()
        return True

    def resume_task(self, task_id: int) -> bool:
        if task_id not in self.tasks:
            return False
        task = self.tasks[task_id]
        if task.status != TaskStatus.PAUSED:
            return False
        task.status = TaskStatus.ACTIVE
        task.calculate_next_run()
        task.schedule(self.scheduler, self._stop_event)
        self.save_tasks()
        return True

    def remove_all_completed_task(self) -> None:
        self.tasks = {task_id: task for task_id, task in self.tasks.items() if task.status != TaskStatus.COMPLETED}
        self.save_tasks()

    def start(self) -> None:
        if self.thread is not None:
            return
        self._stop_event.clear()
        # The periodic save does not consume a business task ID.
        saver = ScheduledTask(0, TaskType.INTERVAL, self.save_tasks, interval_seconds=10)
        saver.schedule(self.scheduler, self._stop_event)
        thread = threading.Thread(target=self._run_scheduler, daemon=True)
        thread.start()
        self.thread = thread

    def _run_scheduler(self) -> None:
        while not self._stop_event.is_set():
            delay = None
            try:
                delay = self.scheduler.run(blocking=False)
            except Exception as e:
                print(f"调度器错误: {e}")
            self._stop_event.wait(1 if delay is None else min(delay, 1))

    def stop(self) -> None:
        if self.thread is None:
            return
        self._stop_event.set()
        self.thread.join()
        self.thread = None
        for event in self.scheduler.queue:
            self.scheduler.cancel(event)
        self.save_tasks()

    def save_tasks(self, filename=None) -> None:
        self.state_store.save(self.next_id, self.tasks)

    def load_tasks(self, filename=None) -> None:
        tasks_data = self.state_store.load()
        if not tasks_data:
            return

        self.next_id = max(1, int(tasks_data[0]))

        for task_data in tasks_data[1:]:
            try:
                if task_data["task_id"] == 0:
                    continue
                task = ScheduledTask.from_dict(task_data, self.function_registry)
                self.tasks[task.task_id] = task
                if task.status == TaskStatus.ACTIVE:
                    task.schedule(self.scheduler, self._stop_event)
                if task.task_id >= self.next_id:
                    self.next_id = task.task_id + 1
            except Exception as e:
                print(f"加载任务错误: {e}")

    def list_tasks(self) -> str:
        return format_task_list(self.tasks)

    def show_detail(self, task_id: int):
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

    def _cancel_task_event(self, task: ScheduledTask) -> None:
        if not task.event:
            return
        try:
            self.scheduler.cancel(task.event)
        except ValueError:
            pass
