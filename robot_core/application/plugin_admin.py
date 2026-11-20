from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from robot_core.persistence.storage import SQLiteStorage


def _normalize_status(state: dict[str, Any]) -> dict[str, Any]:
    if state["last_status"] in ("enabled", "reload_requested"):
        state["last_status"] = "unknown"
    return state


class PluginAdmin:
    """保存插件管理请求，并查询 Bot 上次应用的结果。"""

    def __init__(self, storage: SQLiteStorage) -> None:
        self.storage = storage

    def list_plugins(self, names: Iterable[str]) -> list[dict[str, Any]]:
        return [_normalize_status(self.storage.get_plugin_state(name)) for name in sorted(set(names))]

    def list_features(self, keys: Iterable[tuple[str, str]]) -> list[dict[str, Any]]:
        return [
            _normalize_status(self.storage.get_plugin_feature_state(plugin_name, feature_name))
            for plugin_name, feature_name in sorted(set(keys))
        ]

    def set_enabled(self, name: str, enabled: bool) -> None:
        self.storage.set_plugin_enabled(name, enabled)

    def request_reload(self, name: str) -> None:
        self.storage.request_plugin_reload(name)

    def clear_reload(self, name: str) -> None:
        self.storage.clear_plugin_reload(name)

    def set_feature_enabled(self, plugin_name: str, feature_name: str, enabled: bool) -> None:
        self.storage.set_plugin_feature_enabled(plugin_name, feature_name, enabled)

    def request_feature_reload(self, plugin_name: str, feature_name: str) -> None:
        self.storage.request_plugin_feature_reload(plugin_name, feature_name)

    def clear_feature_reload(self, plugin_name: str, feature_name: str) -> None:
        self.storage.clear_plugin_feature_reload(plugin_name, feature_name)
