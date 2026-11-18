from __future__ import annotations

from pathlib import Path

from robot_core.commands.models import CommandEntry
from robot_core.plugins.domain.models import LoadedPlugin
from robot_core.plugins.validation.feature_manifest.manifest_reader import PluginManifestFeatureReader
from robot_core.plugins.validation.feature_manifest.models import (
    PluginFeatureValidationIssue,
    PluginFeatureValidationResult,
)
from robot_core.plugins.validation.feature_manifest.rules import PluginFeatureRuleValidator
from robot_core.plugins.validation.feature_manifest.scanner import PluginFeatureScanner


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
        self.scanner = scanner or PluginFeatureScanner(self.manifest_reader)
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
        inferred = self.scanner.infer_plugin_features(plugin_dir)
        issues: list[PluginFeatureValidationIssue] = []
        for plugin_name, payload in sorted(inferred.items()):
            manifest_features = payload["manifest_features"]
            for feature in sorted(payload["features"]):
                issues.extend(self.rule_validator.validate_feature(plugin_name, feature, manifest_features.get(feature)))
            for feature, manifest_info in sorted(manifest_features.items()):
                issues.extend(self.rule_validator.validate_feature(plugin_name, feature, manifest_info))
        checked_count = sum(len(payload["features"]) for payload in inferred.values())
        return PluginFeatureValidationResult(checked_features=checked_count, issues=issues)

    @staticmethod
    def _registered_features(command_entries: list[CommandEntry], loaded_names: set[str]) -> dict[str, set[str]]:
        result: dict[str, set[str]] = {}
        for entry in command_entries:
            if entry.plugin not in loaded_names:
                continue
            result.setdefault(entry.plugin, set()).add(entry.feature)
        return result
