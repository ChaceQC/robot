from __future__ import annotations

from typing import Any


class PluginStorageMixin:
    """插件状态 Facade。"""

    def get_plugin_state(self, name: str) -> dict[str, Any]:
        return self.repositories.plugin_state.get_plugin_state(name)

    def set_plugin_enabled(self, name: str, enabled: bool) -> None:
        self.repositories.plugin_state.set_plugin_enabled(name, enabled)

    def request_plugin_reload(self, name: str) -> None:
        self.repositories.plugin_state.request_plugin_reload(name)

    def clear_plugin_reload(self, name: str) -> None:
        self.repositories.plugin_state.clear_plugin_reload(name)

    def update_plugin_status(self, name: str, status: str, error: str = "") -> None:
        self.repositories.plugin_state.update_plugin_status(name, status, error)

    def list_plugin_states(self) -> list[dict[str, Any]]:
        return self.repositories.plugin_state.list_plugin_states()

    def get_plugin_feature_state(self, plugin_name: str, feature_name: str) -> dict[str, Any]:
        return self.repositories.plugin_state.get_plugin_feature_state(plugin_name, feature_name)

    def set_plugin_feature_enabled(self, plugin_name: str, feature_name: str, enabled: bool) -> None:
        self.repositories.plugin_state.set_plugin_feature_enabled(plugin_name, feature_name, enabled)

    def request_plugin_feature_reload(self, plugin_name: str, feature_name: str) -> None:
        self.repositories.plugin_state.request_plugin_feature_reload(plugin_name, feature_name)

    def clear_plugin_feature_reload(self, plugin_name: str, feature_name: str) -> None:
        self.repositories.plugin_state.clear_plugin_feature_reload(plugin_name, feature_name)

    def plugin_has_feature_reload(self, plugin_name: str) -> bool:
        return self.repositories.plugin_state.plugin_has_feature_reload(plugin_name)

    def update_plugin_feature_status(
        self,
        plugin_name: str,
        feature_name: str,
        status: str,
        error: str = "",
    ) -> None:
        self.repositories.plugin_state.update_plugin_feature_status(plugin_name, feature_name, status, error)
