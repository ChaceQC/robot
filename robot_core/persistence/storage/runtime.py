from __future__ import annotations

from typing import Any, Iterable


class RuntimeStorageMixin:
    """消息统计和调度器状态 Facade。"""

    def increment_message_stat(self, group_id: str, date: str, user_id: str, nickname: str) -> None:
        self.repositories.message_stats.increment(group_id, date, user_id, nickname)

    def increment_message_stats(self, rows: Iterable[tuple[str, str, str, str, int]]) -> None:
        self.repositories.message_stats.increment_many(rows)

    def get_message_stats(self, group_id: str, date: str) -> dict[str, list[Any]]:
        return self.repositories.message_stats.get(group_id, date)

    def save_scheduler_state(self, value: Any) -> None:
        self.repositories.scheduler_state.save(value)

    def load_scheduler_state(self, default: Any = None) -> Any:
        return self.repositories.scheduler_state.load(default)
