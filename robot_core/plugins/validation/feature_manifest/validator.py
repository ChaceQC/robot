from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from robot_core.plugins.discovery.manifest import PluginManifestReader
from robot_core.plugins.validation.feature_manifest.manifest_reader import PluginManifestFeatureReader
from robot_core.plugins.validation.feature_manifest.models import (
    PluginFeatureValidationIssue,
    PluginFeatureValidationResult,
)
from robot_core.plugins.validation.feature_manifest.rules import PluginFeatureRuleValidator
from robot_core.plugins.validation.feature_manifest.scanner import PluginFeatureScanner

if TYPE_CHECKING:
    from robot_core.commands.models import CommandEntry
    from robot_core.plugins.domain.models import LoadedPlugin


class PluginFeatureManifestValidator:
    """校验插件小功能是否在 plugin.json.features 中有完整说明。"""

    def __init__(
        self,
        *,
        manifest_reader: PluginManifestFeatureReader | None = None,
        scanner: PluginFeatureScanner | None = None,
        rule_validator: PluginFeatureRuleValidator | None = None,
    ) -> None:
        self.manifest_reader = manifest_reader or PluginManifestFeatureReader()
        self.scanner = scanner or PluginFeatureScanner()
        self.rule_validator = rule_validator or PluginFeatureRuleValidator()

    def validate(
        self,
        *,
        loaded_plugins: list[LoadedPlugin],
        command_entries: list[CommandEntry],
    ) -> PluginFeatureValidationResult:
        loaded_by_name = {plugin.name: plugin for plugin in loaded_plugins}
        registered_features = self._registered_features(command_entries, set(loaded_by_name))
        issues: list[PluginFeatureValidationIssue] = []

        for plugin_name, features in sorted(registered_features.items()):
            manifest_features = self.manifest_reader.manifest_features(loaded_by_name[plugin_name].path)
            for feature in sorted(features):
                issues.extend(
                    self.rule_validator.validate_feature(
                        plugin_name,
                        feature,
                        manifest_features.get(feature),
                    )
                )

        checked_count = sum(len(features) for features in registered_features.values())
        return PluginFeatureValidationResult(checked_features=checked_count, issues=issues)

    def validate_static(self, plugin_dir: Path) -> PluginFeatureValidationResult:
        manifest_reader = PluginManifestReader()
        issues: list[PluginFeatureValidationIssue] = []
        checked_count = 0
        for root in sorted(plugin_dir.iterdir()):
            if not root.is_dir() or root.name.startswith("_") or not (root / "plugin.json").exists():
                continue
            try:
                plugin = manifest_reader.read(root)
            except (OSError, ValueError):
                issues.append(PluginFeatureValidationIssue(root.name, "plugin.json", "清单无效或入口文件不存在"))
                continue

            manifest_features = plugin.manifest.get("features", {})
            if not isinstance(manifest_features, dict):
                issues.append(PluginFeatureValidationIssue(plugin.name, "plugin.json", "features 必须是对象"))
                continue
            try:
                features = self.scanner.infer_features_from_python(root, entry=plugin.entry)
            except SyntaxError as exc:
                source = Path(exc.filename or plugin.entry).name
                issues.append(PluginFeatureValidationIssue(plugin.name, source, f"第 {exc.lineno} 行有语法错误"))
                continue
            except (OSError, UnicodeError):
                issues.append(PluginFeatureValidationIssue(plugin.name, "源码", "无法读取 UTF-8 源码"))
                continue

            for feature in sorted(features | manifest_features.keys()):
                issues.extend(self.rule_validator.validate_feature(plugin.name, feature, manifest_features.get(feature)))
            checked_count += len(features)
        return PluginFeatureValidationResult(checked_features=checked_count, issues=issues)

    @staticmethod
    def _registered_features(command_entries: list[CommandEntry], loaded_names: set[str]) -> dict[str, set[str]]:
        result: dict[str, set[str]] = {}
        for entry in command_entries:
            if entry.plugin not in loaded_names:
                continue
            result.setdefault(entry.plugin, set()).add(entry.feature)
        return result
