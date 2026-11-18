from __future__ import annotations

from typing import Any

from robot_core.observability import logger
from robot_core.observability.timing import format_duration
from robot_core.plugins.domain.models import FailedPlugin, LoadedPlugin, PluginSpec


log = logger.get_logger("plugin_runtime")


class PluginLoadStateService:
    """插件加载状态服务。

    只负责插件启停/重载状态处理、旧命令移除和加载结果落库。
    """

    def __init__(self, bot: Any) -> None:
        self.bot = bot

    def prepare(self, plugin: PluginSpec) -> bool:
        state = self.bot.storage.get_plugin_state(plugin.name)
        if not state["enabled"]:
            self.mark_disabled(plugin)
            return False

        if state["reload_requested"] or self.bot.storage.plugin_has_feature_reload(plugin.name):
            self.bot.remove_plugin_commands(plugin.name)
            self.bot.storage.clear_plugin_reload(plugin.name)
        return True

    def mark_disabled(self, plugin: PluginSpec) -> None:
        self.bot.storage.update_plugin_status(plugin.name, "disabled")
        log.info("插件已禁用，跳过加载 name=%s path=%s", plugin.name, plugin.root)

    def mark_loaded(self, loaded: LoadedPlugin) -> LoadedPlugin:
        self.bot.storage.update_plugin_status(loaded.name, "loaded", "")
        log.info(
            "插件加载成功 name=%s commands=%s cost=%s",
            loaded.name,
            loaded.commands,
            format_duration(loaded.load_time),
        )
        return loaded

    def mark_dependency_failed(self, plugin: PluginSpec, error: str, missing_dependency: str | None) -> FailedPlugin:
        self.bot.storage.update_plugin_status(plugin.name, "failed", error)
        log.error("插件依赖缺失 name=%s path=%s %s", plugin.name, plugin.entry, error)
        return FailedPlugin(plugin.name, plugin.entry, error, missing_dependency)

    def mark_failed(self, plugin: PluginSpec, error: str) -> FailedPlugin:
        self.bot.storage.update_plugin_status(plugin.name, "failed", error)
        log.exception("插件加载异常 name=%s path=%s", plugin.name, plugin.entry)
        return FailedPlugin(plugin.name, plugin.entry, error, None)
