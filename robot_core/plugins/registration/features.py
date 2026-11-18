from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any, Protocol


class ModuleFeature(Protocol):
    """模块式插件功能。

    功能模块对外暴露 `register(context)`，由插件入口按顺序注册。
    """

    def register(self, context: Any) -> None:
        """注册功能命令或事件。"""


class ClassFeature(Protocol):
    """类式插件功能实例。"""

    def register(self) -> None:
        """注册功能命令或事件。"""


FeatureClassFactory = Callable[[Any], ClassFeature]
PluginSetup = Callable[[Any], None]


def setup_feature_modules(features: Iterable[ModuleFeature]) -> PluginSetup:
    """生成模块式 feature 的插件 setup 函数。"""

    ordered_features = tuple(features)

    def setup(context: Any) -> None:
        for feature in ordered_features:
            feature.register(context)

    return setup


def setup_feature_classes(feature_classes: Iterable[FeatureClassFactory]) -> PluginSetup:
    """生成类式 feature 的插件 setup 函数。"""

    ordered_feature_classes = tuple(feature_classes)

    def setup(context: Any) -> None:
        for feature_cls in ordered_feature_classes:
            feature_cls(context).register()

    return setup
