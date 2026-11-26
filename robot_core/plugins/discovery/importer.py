from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType


class PluginModuleImporter:
    """动态导入插件入口模块。"""

    @staticmethod
    def invalidate_cache(plugin_dir: Path) -> None:
        """旧 Bot 停止后，清除插件目录里的模块缓存。"""
        importlib.invalidate_caches()
        plugin_dir = plugin_dir.resolve()
        for name, module in sys.modules.copy().items():
            source = getattr(module, "__file__", None)
            if source and Path(source).is_relative_to(plugin_dir):
                sys.modules.pop(name, None)

    def import_module(self, module_name: str, path: Path) -> ModuleType:
        spec = importlib.util.spec_from_file_location(module_name, path)
        if spec is None or spec.loader is None:
            raise ImportError(f"无法创建模块 spec: {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        return module
