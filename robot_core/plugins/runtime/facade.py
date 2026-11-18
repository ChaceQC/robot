from __future__ import annotations

"""插件运行时聚合入口。"""

from robot_core.plugins.dependencies.guard import PluginDependencyError, PluginDependencyGuard
from robot_core.plugins.dependencies.resolver import PluginDependencyResolver
from robot_core.plugins.discovery.importer import PluginModuleImporter
from robot_core.plugins.discovery.manifest import PluginManifestReader
from robot_core.plugins.discovery.service import PluginDiscoveryService
from robot_core.plugins.domain.models import FailedPlugin, LoadedPlugin, PluginDependency, PluginSpec
from robot_core.plugins.loading.records import PluginLoadRecords
from robot_core.plugins.loading.service import PluginLoadService
from robot_core.plugins.loading.setup_executor import PluginSetupExecutor
from robot_core.plugins.loading.state import PluginLoadStateService
from robot_core.plugins.runtime.context import PluginContext
from robot_core.plugins.runtime.manager import PluginManager
from robot_core.plugins.runtime.registry import PluginRuntimeRegistry
from robot_core.plugins.runtime.synchronizer import PluginRuntimeSynchronizer

__all__ = [
    "FailedPlugin",
    "LoadedPlugin",
    "PluginContext",
    "PluginDependency",
    "PluginDependencyError",
    "PluginDependencyGuard",
    "PluginDependencyResolver",
    "PluginDiscoveryService",
    "PluginLoadRecords",
    "PluginLoadStateService",
    "PluginLoadService",
    "PluginManager",
    "PluginManifestReader",
    "PluginModuleImporter",
    "PluginRuntimeRegistry",
    "PluginSetupExecutor",
    "PluginRuntimeSynchronizer",
    "PluginSpec",
]
