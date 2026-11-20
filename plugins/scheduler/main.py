from __future__ import annotations

from collections.abc import Callable

from plugins.scheduler.features.controller import SchedulerController
from plugins.scheduler.features import scheduler
from plugins.scheduler.services.task_scheduler import TaskScheduler


def setup(context) -> Callable[[], None]:
    tasks = TaskScheduler(context.storage, context.reply, context.background_executor)
    tasks.load_tasks()
    scheduler.register(context, SchedulerController(tasks, context.reply))
    admin = context.bot.scheduler_admin

    def start() -> None:
        tasks.start()
        admin.scheduler = tasks

    def stop() -> None:
        admin.scheduler = None
        tasks.stop()

    context.on_start(start)
    return stop
