from __future__ import annotations

import json
from pathlib import Path

from robot_core.plugins.dependencies.resolver import PluginDependencyResolver
from robot_core.plugins.domain.models import PluginSpec


class PluginManifestReader:
    """读取并校验 plugin.json。"""

    def __init__(self, dependency_resolver: PluginDependencyResolver | None = None) -> None:
        self.dependency_resolver = dependency_resolver or PluginDependencyResolver()

    def read(self, root: Path) -> PluginSpec:
        manifest_path = root / "plugin.json"
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"plugin.json 不是合法 JSON: {exc}") from exc
        if not isinstance(manifest, dict):
            raise ValueError("plugin.json 顶层必须是对象")
        name = str(manifest.get("name") or root.name).strip().replace("-", "_")
        if not name:
            raise ValueError("plugin.json 缺少 name")
        entry_name = str(manifest.get("entry") or "main.py")
        entry = root / entry_name
        if not entry.exists() or not entry.is_file():
            raise ValueError(f"入口文件不存在: {entry_name}")
        dependencies = self.dependency_resolver.parse_dependencies(manifest.get("dependencies", []))
        return PluginSpec(name=name, root=root, entry=entry, manifest=manifest, dependencies=dependencies)
