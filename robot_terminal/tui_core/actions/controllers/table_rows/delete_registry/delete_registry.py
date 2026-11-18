from __future__ import annotations

from collections.abc import Callable
from typing import Any

from robot_terminal.services.database import DbManager

DeleteHandler = Callable[[dict[str, Any]], None]


class BusinessTableDeleteRegistry:
    """SQLite 普通业务表删除策略注册表。"""

    def __init__(self, db: DbManager) -> None:
        self.db = db
        self.handlers: dict[str, DeleteHandler] = {
            "auto_apply_refusals": self._delete_auto_apply_refusal,
            "ai_sessions": self._delete_ai_session,
            "scheduled_state": self._delete_scheduled_state,
            "usage_counters": self._delete_usage_counter,
            "feature_items": self._delete_feature_item,
            "permission_subjects": self._delete_permission_subject,
        }

    def delete(self, table_name: str, row: dict[str, Any]) -> bool:
        handler = self.handlers.get(table_name)
        if handler is not None:
            handler(row)
            return True
        return self.db.delete_row(table_name, row)

    def _delete_auto_apply_refusal(self, row: dict[str, Any]) -> None:
        self.db.refusal_del(str(row["user_id"]))

    def _delete_ai_session(self, row: dict[str, Any]) -> None:
        self.db.ai_del(str(row["user_id"]))

    def _delete_scheduled_state(self, row: dict[str, Any]) -> None:
        self.db.schedule_clear()

    def _delete_usage_counter(self, row: dict[str, Any]) -> None:
        self.db.counter_del(str(row["namespace"]), str(row["subject_id"]))

    def _delete_feature_item(self, row: dict[str, Any]) -> None:
        self.db.feature_del(str(row["namespace"]), str(row["item"]))

    def _delete_permission_subject(self, row: dict[str, Any]) -> None:
        self.db.permission_del(str(row["kind"]), str(row["subject_id"]))
