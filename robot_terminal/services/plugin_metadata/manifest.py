from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from robot_core.foundation.paths import PLUGIN_DIR


class PluginManifestReader:
    """读取插件 manifest 并提供插件目录遍历。"""

    def __init__(self, plugin_dir: Path = PLUGIN_DIR) -> None:
        self.plugin_dir = plugin_dir

    def plugin_roots(self) -> list[Path]:
        self.plugin_dir.mkdir(parents=True, exist_ok=True)
        return [
            path
            for path in sorted(self.plugin_dir.iterdir())
            if path.is_dir() and not path.name.startswith("_") and (path / "plugin.json").exists()
        ]

    def read_for_root(self, root: Path) -> dict[str, Any]:
        return self.read_manifest(root / "plugin.json")

    def plugin_name(self, root: Path, manifest: dict[str, Any]) -> str:
        name = str(manifest.get("name") or root.name).strip().replace("-", "_")
        return name or root.name.replace("-", "_")

    def plugin_metadata(self, root: Path, manifest: dict[str, Any]) -> dict[str, str]:
        name = self.plugin_name(root, manifest)
        return {
            "display_name": str(manifest.get("display_name") or name),
            "description": str(manifest.get("description") or ""),
        }

    @staticmethod
    def feature_manifest(manifest: dict[str, Any]) -> dict[str, object]:
        features = manifest.get("features", {})
        return features if isinstance(features, dict) else {}

    @staticmethod
    def read_manifest(manifest_path: Path) -> dict[str, Any]:
        try:
            loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
            return loaded if isinstance(loaded, dict) else {}
        except Exception:
            return {}
