from __future__ import annotations

from pathlib import Path
from typing import Any

from robot_core.observability import logger
from robot_core.plugins.discovery.manifest import PluginManifestReader
from robot_core.plugins.domain.models import FailedPlugin, PluginSpec


log = logger.get_logger("plugin_runtime")


class PluginDiscoveryService:
    """插件发现服务。

    只负责扫描插件目录、读取 manifest，并把配置错误转换为 `FailedPlugin`。
    """

    def __init__(self, manifest_reader: PluginManifestReader, storage: Any) -> None:
        self.manifest_reader = manifest_reader
        self.storage = storage

    def discover(self, plugin_dir: str | Path) -> tuple[list[PluginSpec], list[FailedPlugin]]:
        root_dir = Path(plugin_dir)
        root_dir.mkdir(parents=True, exist_ok=True)
        plugins: list[PluginSpec] = []
        failed: list[FailedPlugin] = []
        for root in sorted(root_dir.iterdir()):
            if not root.is_dir() or root.name.startswith("_"):
                continue
            manifest_path = root / "plugin.json"
            if not manifest_path.exists():
                continue
            try:
                plugins.append(self.manifest_reader.read(root))
            except Exception as exc:
                plugin_name = root.name.replace("-", "_")
                error = f"插件配置无效: {exc}"
                failed.append(FailedPlugin(plugin_name, root, error))
                self.storage.update_plugin_status(plugin_name, "failed", error)
                log.exception("插件配置无效 path=%s", root)
        return plugins, failed
