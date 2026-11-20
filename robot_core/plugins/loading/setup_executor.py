from __future__ import annotations

import time
from typing import Any

from robot_core.plugins.discovery.importer import PluginModuleImporter
from robot_core.plugins.domain.models import LoadedPlugin, PluginSpec
from robot_core.plugins.runtime.context import PluginContext


class PluginSetupExecutor:
    """插件入口导入和 setup(context) 执行器。"""

    def __init__(self, *, bot: Any, module_importer: PluginModuleImporter) -> None:
        self.bot = bot
        self.module_importer = module_importer

    def execute(self, *, plugin: PluginSpec, module_name: str) -> LoadedPlugin:
        start = time.perf_counter()
        router = self.bot.command_router
        before = len(router.entries)
        module = self.module_importer.import_module(module_name, plugin.entry)
        setup = getattr(module, "setup", None)
        if not callable(setup):
            raise RuntimeError("插件缺少 setup(context) 入口")
        try:
            context = PluginContext(self.bot, plugin)
            cleanup = setup(context)
            if cleanup is not None and not callable(cleanup):
                raise TypeError("setup(context) 只能返回无参清理函数或 None")
        except Exception:
            router.remove_plugin_commands(plugin.name)
            raise
        commands = len(router.entries) - before
        return LoadedPlugin(
            plugin.name,
            plugin.entry,
            commands,
            time.perf_counter() - start,
            cleanup,
            tuple(context.startup_callbacks),
        )
