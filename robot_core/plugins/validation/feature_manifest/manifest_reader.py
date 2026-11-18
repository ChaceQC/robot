from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class PluginManifestFeatureReader:
    """读取插件 manifest 与 features 配置。"""

    def manifest_features(self, plugin_path: Path) -> dict[str, object]:
        plugin_root = plugin_path if plugin_path.is_dir() else plugin_path.parent
        manifest = self.read_manifest(plugin_root / "plugin.json")
        features = manifest.get("features", {})
        return features if isinstance(features, dict) else {}

    def plugin_name(self, root: Path, manifest: dict[str, Any]) -> str:
        manifest_name = str(manifest.get("name") or root.name).strip().replace("-", "_")
        return manifest_name or root.name.replace("-", "_")

    @staticmethod
    def read_manifest(manifest_path: Path) -> dict[str, Any]:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            return {}
        return manifest if isinstance(manifest, dict) else {}
