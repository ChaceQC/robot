from __future__ import annotations

from typing import Any

from robot_core.observability import logger
from robot_core.plugins.domain.models import FailedPlugin, LoadedPlugin, PluginSpec
from robot_core.plugins.loading.records import PluginLoadRecords
from robot_core.plugins.loading.service import PluginLoadService
from robot_core.plugins.runtime.registry import PluginRuntimeRegistry


log = logger.get_logger("plugin_runtime")


class PluginRuntimeSynchronizer:
    """运行期插件状态同步服务。"""

    def __init__(self, bot: Any, loader: PluginLoadService) -> None:
        self.bot = bot
        self.loader = loader

    def sync(
        self,
        plugins: list[PluginSpec],
        loaded: list[LoadedPlugin],
    ) -> tuple[list[LoadedPlugin], list[FailedPlugin]]:
        registry = PluginRuntimeRegistry(self.bot, loaded)
        records = PluginLoadRecords()

        for plugin in plugins:
            state = self.bot.storage.get_plugin_state(plugin.name)
            is_loaded = registry.is_loaded(plugin.name)
            has_commands = registry.has_commands(plugin.name)

            if not state["enabled"]:
                if registry.is_active(plugin.name):
                    removed = registry.remove(plugin.name)
                    self.bot.storage.update_plugin_status(plugin.name, "disabled", "")
                    log.info("运行期卸载插件 name=%s commands=%s", plugin.name, removed)
                continue

            reload_requested = state["reload_requested"] or self.bot.storage.plugin_has_feature_reload(plugin.name)
            if reload_requested or not is_loaded:
                if registry.is_active(plugin.name):
                    registry.remove(plugin.name)
                log.info("运行期加载/重载插件 name=%s reload=%s loaded_before=%s", plugin.name, reload_requested, is_loaded)
                result = self.loader.load(plugin)
                if isinstance(result, LoadedPlugin):
                    registry.add(result)
                elif isinstance(result, FailedPlugin):
                    records.record(result)
        return registry.to_loaded_list(), records.failed
