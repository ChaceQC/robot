from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PluginFeatureValidationIssue:
    plugin: str
    feature: str
    reason: str


@dataclass(frozen=True, slots=True)
class PluginFeatureValidationResult:
    checked_features: int
    issues: list[PluginFeatureValidationIssue]

    @property
    def ok(self) -> bool:
        return not self.issues
