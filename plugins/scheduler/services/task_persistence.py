from __future__ import annotations

from typing import Any

from robot_core.persistence.storage import get_storage
from plugins.scheduler.services.task_models import ScheduledTask


class SchedulerStateStore:
    def __init__(self) -> None:
        self.storage = get_storage()

    def save(self, next_id: int, tasks: dict[int, ScheduledTask]) -> None:
        tasks_data: list[Any] = [next_id]
        tasks_data.extend(task.to_dict() for task in tasks.values())
        self.storage.save_scheduler_state(tasks_data)

    def load(self) -> list[Any] | None:
        return self.storage.load_scheduler_state(None)

