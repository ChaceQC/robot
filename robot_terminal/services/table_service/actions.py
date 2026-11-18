from __future__ import annotations

import sqlite3

from robot_core.persistence.storage import SQLiteStorage


class TerminalTableActionService:
    """终端表格动作服务。"""

    def __init__(self, *, storage: SQLiteStorage, conn: sqlite3.Connection) -> None:
        self.storage = storage
        self.conn = conn

    def plugin_enable(self, name: str, enabled: bool) -> None:
        self.storage.set_plugin_enabled(name, enabled)

    def plugin_reload(self, name: str) -> None:
        self.storage.request_plugin_reload(name)

    def plugin_clear_reload(self, name: str) -> None:
        self.storage.clear_plugin_reload(name)

    def plugin_feature_enable(self, plugin_name: str, feature_name: str, enabled: bool) -> None:
        self.storage.set_plugin_feature_enabled(plugin_name, feature_name, enabled)

    def plugin_feature_reload(self, plugin_name: str, feature_name: str) -> None:
        self.storage.request_plugin_feature_reload(plugin_name, feature_name)

    def plugin_feature_clear_reload(self, plugin_name: str, feature_name: str) -> None:
        self.storage.clear_plugin_feature_reload(plugin_name, feature_name)

    def permission_del(self, kind: str, subject_id: str) -> None:
        self.storage.remove_permission(kind, subject_id)

    def feature_del(self, namespace: str, item: str) -> None:
        self.storage.delete_feature_item(namespace, item)

    def counter_del(self, namespace: str, subject_id: str) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM usage_counters WHERE namespace=? AND subject_id=?", (namespace, subject_id))

    def refusal_del(self, user_id: str) -> None:
        self.storage.delete_refusal(user_id)

    def ai_del(self, user_id: str) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM ai_sessions WHERE user_id=?", (user_id,))

    def schedule_clear(self) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM scheduled_state")
