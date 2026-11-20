from __future__ import annotations

from typing import Any

from robot_core.observability import logger
from robot_core.plugins.domain.models import FailedPlugin, LoadedPlugin


log = logger.get_logger("plugin_runtime")


class PluginRuntimeRegistry:
    """运行期插件已加载状态注册表。

    封装 loaded 列表、loaded_names 和当前路由器已注册命令集合。
    """

    def __init__(self, bot: Any, loaded: list[LoadedPlugin]) -> None:
        self.bot = bot
        self._loaded = list(loaded)
        self.loaded_names = {item.name for item in self._loaded}
        self.registered_names = {entry.plugin for entry in self.bot.command_router.entries}

    def is_loaded(self, plugin_name: str) -> bool:
        return plugin_name in self.loaded_names

    def has_commands(self, plugin_name: str) -> bool:
        return plugin_name in self.registered_names

    def is_active(self, plugin_name: str) -> bool:
        return self.is_loaded(plugin_name) or self.has_commands(plugin_name)

    def start(self, plugin: LoadedPlugin) -> FailedPlugin | None:
        """执行待启动回调，启动失败时卸载该插件。"""
        callbacks = plugin.startup_callbacks
        plugin.startup_callbacks = ()
        try:
            for callback in callbacks:
                callback()
        except Exception as exc:
            self.remove(plugin.name)
            error = str(exc)
            self.bot.storage.update_plugin_status(plugin.name, "failed", error)
            log.exception("插件启动异常 name=%s path=%s", plugin.name, plugin.path)
            return FailedPlugin(plugin.name, plugin.path, error)
        return None

    def remove(self, plugin_name: str) -> int:
        removed = self.bot.command_router.remove_plugin_commands(plugin_name)
        plugin = next((item for item in self._loaded if item.name == plugin_name), None)
        self._loaded = [item for item in self._loaded if item.name != plugin_name]
        self.loaded_names.discard(plugin_name)
        self.registered_names.discard(plugin_name)
        if plugin is not None and plugin.cleanup is not None:
            try:
                plugin.cleanup()
            except Exception:
                log.exception("插件停止失败 name=%s", plugin_name)
        return removed

    def add(self, loaded: LoadedPlugin) -> None:
        self._loaded.append(loaded)
        self.loaded_names.add(loaded.name)
        self.registered_names.add(loaded.name)

    def to_loaded_list(self) -> list[LoadedPlugin]:
        return list(self._loaded)
