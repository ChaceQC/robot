from __future__ import annotations

from robot_core.plugins.validation.feature_manifest.models import PluginFeatureValidationIssue


class PluginFeatureRuleValidator:
    """校验 plugin.json.features 中单个 feature 描述。"""

    def validate_feature(
        self,
        plugin_name: str,
        feature: str,
        manifest_info: object,
    ) -> list[PluginFeatureValidationIssue]:
        if manifest_info is None:
            return [
                PluginFeatureValidationIssue(
                    plugin_name,
                    feature,
                    "plugin.json.features 缺少该 feature",
                )
            ]
        if not isinstance(manifest_info, dict):
            return [PluginFeatureValidationIssue(plugin_name, feature, "feature 描述必须是对象")]

        issues: list[PluginFeatureValidationIssue] = []
        if not str(manifest_info.get("display_name") or "").strip():
            issues.append(PluginFeatureValidationIssue(plugin_name, feature, "feature 缺少 display_name"))
        if not str(manifest_info.get("description") or "").strip():
            issues.append(PluginFeatureValidationIssue(plugin_name, feature, "feature 缺少 description"))
        return issues
