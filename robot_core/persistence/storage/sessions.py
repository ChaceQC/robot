from __future__ import annotations

from typing import Any


class SessionStorageMixin:
    """入群申请拒绝记录与 AI 会话 Facade。"""

    def get_refusal(self, user_id: str) -> dict[str, float | int] | None:
        return self.repositories.auto_apply.get_refusal(user_id)

    def set_refusal(self, user_id: str, times: int, last_time: float | None = None) -> None:
        self.repositories.auto_apply.set_refusal(user_id, times, last_time)

    def delete_refusal(self, user_id: str) -> None:
        self.repositories.auto_apply.delete_refusal(user_id)

    def all_refusals(self) -> dict[str, dict[str, float | int]]:
        return self.repositories.auto_apply.all_refusals()

    def load_ai_sessions(self) -> dict[str, dict[str, Any]]:
        return self.repositories.ai_session.load_all()

    def save_ai_session(
        self, user_id: str, session: dict[str, Any], *, count_delta: int | None = None,
    ) -> None:
        self.repositories.ai_session.save(user_id, session, count_delta=count_delta)

    def save_ai_sessions(self, sessions: dict[str, dict[str, Any]]) -> None:
        self.repositories.ai_session.save_all(sessions)
