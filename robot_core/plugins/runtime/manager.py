from __future__ import annotations

from pathlib import Path
from typing import Any

from robot_core.observability import logger
from robot_core.plugins.dependencies.resolver import PluginDependencyResolver
from robot_core.plugins.discovery.importer import PluginModuleImporter
from robot_core.plugins.discovery.manifest import PluginManifestReader
from robot_core.plugins.discovery.service import PluginDiscoveryService
from robot_core.plugins.domain.models import FailedPlugin, LoadedPlugin, PluginSpec
from robot_core.plugins.loading.records import PluginLoadRecords
from robot_core.plugins.loading.service import PluginLoadResult, PluginLoadService
from robot_core.plugins.runtime.registry import PluginRuntimeRegistry
from robot_core.plugins.runtime.synchronizer import PluginRuntimeSynchronizer


log = logger.get_logger("plugin_runtime")


class PluginManager:
    """插件生命周期 Facade。

    具体职责已经拆分到：
    - `PluginDiscoveryService`：插件发现与 manifest 读取。
    - `PluginLoadService`：单插件依赖处理、导入和 setup。
    - `PluginLoadRecords`：加载成功/失败结果记录。
    - `PluginRuntimeSynchronizer`：运行期启停/重载同步。
    """

    def __init__(self, bot: Any, plugin_dir: str | Path) -> None:
        self.bot = bot
        self.plugin_dir = Path(plugin_dir)
        self.records = PluginLoadRecords()
        self.dependency_resolver = PluginDependencyResolver()
        self.manifest_reader = PluginManifestReader(self.dependency_resolver)
        self.module_importer = PluginModuleImporter()
        self.discovery_service = PluginDiscoveryService(self.manifest_reader, self.bot.storage)
        self.loader_service = PluginLoadService(self.bot, self.dependency_resolver, self.module_importer)
        self.runtime_synchronizer = PluginRuntimeSynchronizer(self.bot, self.loader_service)

    def load_all(self) -> None:
        plugins = self.discover_plugins()
        log.info("开始加载插件 dir=%s count=%s", self.plugin_dir, len(plugins))
        for plugin in plugins:
            self.load_one(plugin)
        self.records.log_summary()

    def start(self) -> None:
        """激活已收集的插件启动回调。"""
        registry = PluginRuntimeRegistry(self.bot, self.loaded)
        failures: list[FailedPlugin] = []
        for plugin in self.loaded:
            failure = registry.start(plugin)
            if failure is not None:
                failures.append(failure)
        self.records.replace_loaded(registry.to_loaded_list())
        self.records.record_failures(failures)

    def sync_runtime(self) -> None:
        """同步 SQLite 中的插件启停/重载状态到当前运行中的 Bot。"""

        plugins = self.discover_plugins()
        loaded, failures = self.runtime_synchronizer.sync(plugins, self.loaded)
        self.records.replace_loaded(loaded)
        self.records.record_failures(failures)

    def discover_plugins(self) -> list[PluginSpec]:
        plugins, failures = self.discovery_service.discover(self.plugin_dir)
        self.records.record_failures(failures)
        return plugins

    def load_one(self, plugin: PluginSpec) -> PluginLoadResult:
        result = self.loader_service.load(plugin, auto_install_dependencies=self.bot.auto_install_dependencies)
        self.records.record(result)
        return result

    def shutdown(self) -> None:
        registry = PluginRuntimeRegistry(self.bot, self.loaded)
        for plugin in reversed(self.loaded):
            registry.remove(plugin.name)
        self.records.replace_loaded([])

    @property
    def loaded(self) -> list[LoadedPlugin]:
        return self.records.loaded

    @property
    def failed(self) -> list[FailedPlugin]:
        return self.records.failed
