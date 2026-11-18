from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

from robot_core.plugins.validation.feature_manifest.manifest_reader import PluginManifestFeatureReader


class PluginFeatureScanner:
    """从插件目录和 Python AST 推断插件小功能。"""

    def __init__(self, manifest_reader: PluginManifestFeatureReader | None = None) -> None:
        self.manifest_reader = manifest_reader or PluginManifestFeatureReader()

    def infer_plugin_features(self, plugin_dir: Path) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        if not plugin_dir.exists():
            return result

        for root in sorted(plugin_dir.iterdir()):
            manifest_path = root / "plugin.json"
            if not root.is_dir() or root.name.startswith("_") or not manifest_path.exists():
                continue
            manifest = self.manifest_reader.read_manifest(manifest_path)
            plugin_name = self.manifest_reader.plugin_name(root, manifest)
            result[plugin_name] = {
                "features": self.infer_features_from_python(root),
                "manifest_features": self.manifest_reader.manifest_features(root),
            }
        return result

    def infer_features_from_python(self, root: Path) -> set[str]:
        features: set[str] = set()
        for path in sorted(root.rglob("*.py")):
            if path.name in {"__init__.py", "base.py"}:
                continue
            if "__pycache__" in path.parts:
                continue
            features.update(self.infer_features_from_file(path))
        return features

    def infer_features_from_file(self, path: Path) -> set[str]:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except Exception:
            return set()

        class_features = self._class_feature_names(tree)
        command_calls = [node for node in ast.walk(tree) if self._is_command_call(node)]
        if not command_calls:
            return set()

        explicit_features = {
            value
            for call in command_calls
            for value in [self._keyword_value(call, "feature")]
            if value
        }
        if explicit_features:
            return {self._normalize_feature_name(feature) for feature in explicit_features}
        if class_features:
            return class_features
        if path.name == "main.py":
            inferred_from_handler = {
                value
                for call in command_calls
                for value in [self._handler_name(call)]
                if value
            }
            return {self._normalize_feature_name(feature) for feature in inferred_from_handler}
        return {self._normalize_feature_name(path.stem)}

    @classmethod
    def _class_feature_names(cls, tree: ast.AST) -> set[str]:
        features: set[str] = set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            has_register = any(isinstance(item, ast.FunctionDef) and item.name == "register" for item in node.body)
            if not has_register:
                continue
            for item in node.body:
                if isinstance(item, ast.Assign):
                    targets = [target.id for target in item.targets if isinstance(target, ast.Name)]
                    if "feature_name" in targets and isinstance(item.value, ast.Constant):
                        features.add(cls._normalize_feature_name(str(item.value.value)))
                elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) and item.target.id == "feature_name":
                    if isinstance(item.value, ast.Constant):
                        features.add(cls._normalize_feature_name(str(item.value.value)))
        return features

    @staticmethod
    def _is_command_call(node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "command"

    @staticmethod
    def _keyword_value(call: ast.Call, name: str) -> str:
        for keyword in call.keywords:
            if keyword.arg == name and isinstance(keyword.value, ast.Constant):
                return str(keyword.value.value)
        return ""

    @staticmethod
    def _handler_name(call: ast.Call) -> str:
        if len(call.args) < 2:
            return ""
        handler = call.args[1]
        if isinstance(handler, ast.Name):
            return handler.id
        if isinstance(handler, ast.Attribute):
            return handler.attr
        return ""

    @staticmethod
    def _normalize_feature_name(feature: str) -> str:
        return feature.replace("-", "_")
