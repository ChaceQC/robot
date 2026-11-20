from __future__ import annotations

from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from plugins.scheduler.services.task_presenter import TaskSummary
    from plugins.scheduler.services.task_scheduler import TaskScheduler


type SchedulerAction = Literal["pause", "resume", "delete"]


class SchedulerAdmin:
    """将终端操作交给当前启动的调度器。"""

    def __init__(self) -> None:
        self.scheduler: TaskScheduler | None = None

    def list_tasks(self) -> tuple[TaskSummary, ...] | None:
        scheduler = self.scheduler
        return scheduler.list_tasks() if scheduler is not None else None

    def apply(self, action: SchedulerAction, task_id: int) -> bool | None:
        scheduler = self.scheduler
        if scheduler is None:
            return None
        return {
            "pause": scheduler.pause_task,
            "resume": scheduler.resume_task,
            "delete": scheduler.remove_task,
        }[action](task_id)
