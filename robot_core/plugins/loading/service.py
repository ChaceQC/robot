from __future__ import annotations

from typing import Any

from robot_core.plugins.dependencies.guard import PluginDependencyError, PluginDependencyGuard
from robot_core.plugins.dependencies.resolver import PluginDependencyResolver
from robot_core.plugins.discovery.importer import PluginModuleImporter
from robot_core.plugins.domain.models import FailedPlugin, LoadedPlugin, PluginSpec
from robot_core.plugins.loading.setup_executor import PluginSetupExecutor
from robot_core.plugins.loading.state import PluginLoadStateService

PluginLoadResult = LoadedPlugin | FailedPlugin | None


class PluginLoadService:
    """单插件加载服务。

    具体职责拆分到：
    - `PluginLoadStateService`：启停/重载状态和落库。
    - `PluginDependencyGuard`：依赖缺失检测、自动补齐和重试。
    - `PluginSetupExecutor`：动态导入和 setup(context) 执行。
    """

    def __init__(
        self,
        bot: Any,
        dependency_resolver: PluginDependencyResolver,
        module_importer: PluginModuleImporter,
    ) -> None:
        self.bot = bot
        self.dependency_resolver = dependency_resolver
        self.module_importer = module_importer
        self.state_service = PluginLoadStateService(bot)
        self.dependency_guard = PluginDependencyGuard(dependency_resolver)
        self.setup_executor = PluginSetupExecutor(bot=bot, module_importer=module_importer)

    def load(self, plugin: PluginSpec, *, auto_install_dependencies: bool = False) -> PluginLoadResult:
        if not self.state_service.prepare(plugin):
            return None

        module_name = f"robot_plugin_{plugin.name}_{abs(hash(plugin.entry))}"
        try:
            loaded = self.dependency_guard.run(
                plugin=plugin,
                auto_install_enabled=auto_install_dependencies,
                operation=lambda: self.setup_executor.execute(plugin=plugin, module_name=module_name),
            )
            return self.state_service.mark_loaded(loaded)
        except PluginDependencyError as exc:
            return self.state_service.mark_dependency_failed(plugin, exc.advice, exc.missing_module)
        except Exception as exc:
            return self.state_service.mark_failed(plugin, str(exc))
