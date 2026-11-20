from __future__ import annotations

import importlib.util
import subprocess
from typing import Any

from robot_core.foundation.paths import BASE_DIR
from robot_core.plugins.domain.models import PluginDependency


class PluginDependencyResolver:
    """插件依赖解析、缺失检测和自动安装策略。"""

    def missing_dependencies(self, dependencies: list[PluginDependency]) -> list[PluginDependency]:
        missing: list[PluginDependency] = []
        for dep in dependencies:
            module_name = dep.module
            if importlib.util.find_spec(module_name) is None:
                missing.append(dep)
        return missing

    def parse_dependencies(self, value: Any) -> list[PluginDependency]:
        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError("dependencies 必须是数组")
        result: list[PluginDependency] = []
        for item in value:
            if isinstance(item, str):
                result.append(PluginDependency(module=item.replace("-", "_"), package=item))
            elif isinstance(item, dict):
                module = str(item.get("module") or item.get("name") or item.get("package") or "").strip()
                package = str(item.get("package") or module).strip()
                if not module:
                    raise ValueError(f"依赖项缺少 module/package: {item}")
                result.append(PluginDependency(module=module, package=package))
            else:
                raise ValueError(f"不支持的依赖项: {item!r}")
        return result

    def module_to_package(self, module: str | None) -> str | None:
        if not module:
            return None
        mapping = {
            "bs4": "beautifulsoup4",
            "PIL": "pillow",
            "cv2": "opencv-python",
            "yaml": "pyyaml",
        }
        return mapping.get(module, module.replace("_", "-"))

    def auto_install_dependency(self, package: str) -> None:
        from robot_core.observability import logger

        log = logger.get_logger("plugin_runtime")
        log.warning("插件缺失依赖，自动安装 package=%s", package)
        result = subprocess.run(
            ["uv", "add", package],
            cwd=BASE_DIR,
            text=True,
            encoding="utf-8",
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=300,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stdout.strip() or f"uv add {package} failed")
        log.info("依赖安装完成 package=%s", package)
