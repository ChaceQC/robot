from __future__ import annotations

from collections.abc import Callable

from plugins.scheduler.features.controller import SchedulerController
from plugins.scheduler.features import scheduler


def setup(context) -> Callable[[], None]:
    controller = SchedulerController()
    controller.scheduler.load_tasks()
    scheduler.register(context, controller)
    context.on_start(controller.scheduler.start)
    return controller.scheduler.stop
