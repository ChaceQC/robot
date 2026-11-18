from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from robot_core.observability import logger
from robot_core.plugins.dependencies.resolver import PluginDependencyResolver
from robot_core.plugins.domain.models import PluginSpec


log = logger.get_logger("plugin_runtime")

T = TypeVar("T")


class PluginDependencyError(Exception):
    """插件依赖处理失败。"""

    def __init__(self, advice: str, missing_module: str | None = None) -> None:
        super().__init__(advice)
        self.advice = advice
        self.missing_module = missing_module


class PluginDependencyGuard:
    """插件依赖检查、自动补齐和导入缺失重试策略。"""

    def __init__(self, dependency_resolver: PluginDependencyResolver) -> None:
        self.dependency_resolver = dependency_resolver

    def run(
        self,
        *,
        plugin: PluginSpec,
        auto_install_enabled: bool,
        operation: Callable[[], T],
    ) -> T:
        attempted_auto_install: set[str] = set()
        for attempt in range(2):
            try:
                installed_declared = self.ensure_declared_dependencies(
                    plugin,
                    auto_install_enabled=auto_install_enabled,
                    attempted_auto_install=attempted_auto_install,
                )
                if installed_declared:
                    continue
                return operation()
            except ModuleNotFoundError as exc:
                missing_module = exc.name or self.parse_missing_module(str(exc))
                package = self.dependency_resolver.module_to_package(missing_module)
                if auto_install_enabled and package and package not in attempted_auto_install and attempt == 0:
                    self.install_missing_package(package, missing_module, attempted_auto_install)
                    continue
                advice = self.missing_dependency_advice(missing_module, package, str(exc))
                raise PluginDependencyError(advice, missing_module) from exc

        raise PluginDependencyError(f"插件依赖补齐后仍无法加载: {plugin.name}")

    def ensure_declared_dependencies(
        self,
        plugin: PluginSpec,
        *,
        auto_install_enabled: bool,
        attempted_auto_install: set[str],
    ) -> bool:
        missing_declared = self.dependency_resolver.missing_dependencies(plugin.dependencies)
        if not missing_declared:
            return False

        if not auto_install_enabled:
            dep = missing_declared[0]
            raise PluginDependencyError(f"缺少依赖 {dep.module}，可尝试：uv add {dep.package}", dep.module)

        installed_any = False
        for dep in missing_declared:
            if dep.package in attempted_auto_install:
                advice = f"缺少依赖 {dep.module}，自动 uv add {dep.package} 后仍无法导入"
                raise PluginDependencyError(advice, dep.module)
            self.install_missing_package(dep.package, dep.module, attempted_auto_install)
            installed_any = True
        return installed_any

    def install_missing_package(
        self,
        package: str,
        missing_module: str | None,
        attempted_auto_install: set[str],
    ) -> None:
        try:
            self.dependency_resolver.auto_install_dependency(package)
            attempted_auto_install.add(package)
        except Exception as exc:
            module_text = missing_module or package
            advice = f"缺少依赖 {module_text}，自动 uv add {package} 失败: {exc}"
            log.error("插件依赖自动补齐失败 package=%s missing=%s error=%s", package, missing_module, exc)
            raise PluginDependencyError(advice, missing_module) from exc

    def missing_dependency_advice(self, missing_module: str | None, package: str | None, fallback: str) -> str:
        if not missing_module:
            return fallback
        return f"缺少依赖 {missing_module}，可尝试：uv add {package or missing_module}"

    @staticmethod
    def parse_missing_module(message: str) -> str | None:
        marker = "No module named "
        if marker not in message:
            return None
        return message.split(marker, 1)[1].strip().strip("'\"")
