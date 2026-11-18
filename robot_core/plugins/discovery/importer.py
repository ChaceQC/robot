from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType


class PluginModuleImporter:
    """动态导入插件入口模块。"""

    def import_module(self, module_name: str, path: Path) -> ModuleType:
        spec = importlib.util.spec_from_file_location(module_name, path)
        if spec is None or spec.loader is None:
            raise ImportError(f"无法创建模块 spec: {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        return module
