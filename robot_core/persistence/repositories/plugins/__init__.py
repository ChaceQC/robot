from __future__ import annotations

import sqlite3
from typing import Any

from robot_core.persistence.repositories.base import DumpFunc, LoadFunc, SQLiteRepository
from robot_core.persistence.repositories.plugins.features import PluginFeatureStateRepository
from robot_core.persistence.repositories.plugins.state import PluginCoreStateRepository


class PluginStateRepository(SQLiteRepository):
    """插件状态 Repository 门面。

    对外保持一个插件状态仓库入口，内部按表拆分为：
    - `PluginCoreStateRepository`：管理 `plugin_state`
    - `PluginFeatureStateRepository`：管理 `plugin_feature_state`
    """

    def __init__(
        self,
        conn: sqlite3.Connection,
        lock: Any,
        dumps: DumpFunc,
        loads: LoadFunc,
    ) -> None:
        super().__init__(conn, lock, dumps, loads)
        self.core = PluginCoreStateRepository(conn, lock, dumps, loads)
        self.features = PluginFeatureStateRepository(
            conn,
            lock,
            dumps,
            loads,
            request_plugin_reload=self.core.request_plugin_reload,
        )

    def get_plugin_state(self, name: str) -> dict[str, Any]:
        return self.core.get_plugin_state(name)

    def set_plugin_enabled(self, name: str, enabled: bool) -> None:
        self.core.set_plugin_enabled(name, enabled)

    def request_plugin_reload(self, name: str) -> None:
        self.core.request_plugin_reload(name)

    def clear_plugin_reload(self, name: str) -> None:
        self.core.clear_plugin_reload(name)

    def update_plugin_status(self, name: str, status: str, error: str = "") -> None:
        self.core.update_plugin_status(name, status, error)

    def list_plugin_states(self) -> list[dict[str, Any]]:
        return self.core.list_plugin_states()

    def get_plugin_feature_state(self, plugin_name: str, feature_name: str) -> dict[str, Any]:
        return self.features.get_plugin_feature_state(plugin_name, feature_name)

    def set_plugin_feature_enabled(self, plugin_name: str, feature_name: str, enabled: bool) -> None:
        self.features.set_plugin_feature_enabled(plugin_name, feature_name, enabled)

    def request_plugin_feature_reload(self, plugin_name: str, feature_name: str) -> None:
        self.features.request_plugin_feature_reload(plugin_name, feature_name)

    def clear_plugin_feature_reload(self, plugin_name: str, feature_name: str) -> None:
        self.features.clear_plugin_feature_reload(plugin_name, feature_name)

    def plugin_has_feature_reload(self, plugin_name: str) -> bool:
        return self.features.plugin_has_feature_reload(plugin_name)

    def update_plugin_feature_status(
        self,
        plugin_name: str,
        feature_name: str,
        status: str,
        error: str = "",
    ) -> None:
        self.features.update_plugin_feature_status(plugin_name, feature_name, status, error)


__all__ = [
    "PluginCoreStateRepository",
    "PluginFeatureStateRepository",
    "PluginStateRepository",
]
