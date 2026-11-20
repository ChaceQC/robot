from __future__ import annotations

from typing import Any, Callable

from robot_core.commands.models import CommandTrigger, CmdType
from robot_core.observability import logger
from robot_core.plugins.domain.models import PluginSpec
from robot_core.foundation.types import Type
from robot_core.security.permissions import Permission
from robot_napcat.message import Message


class PluginContext:
    """传递给插件的唯一注册上下文。"""

    def __init__(self, bot: Any, plugin: PluginSpec) -> None:
        self.bot = bot
        self.plugin_name = plugin.name
        self.plugin_root = plugin.root
        self.plugin_package_name = plugin.root.name
        self.manifest = plugin.manifest
        self.CmdType = CmdType
        self.Permission = Permission
        self.Type = Type
        self.reply = bot.reply
        self.storage = bot.storage
        self.background_executor = bot.background_executor
        self.logger = logger.get_logger(f"plugin.{plugin.name}")
        self.startup_callbacks: list[Callable[[], None]] = []

    def on_start(self, callback: Callable[[], None]) -> None:
        """注册无参启动回调，由插件运行阶段按注册顺序执行。"""
        if not callable(callback):
            raise TypeError("on_start(callback) 需要可调用对象")
        self.startup_callbacks.append(callback)

    def command(
        self,
        cmd_type: str,
        handler: Callable[[Message], Any],
        trigger: CommandTrigger = None,
        permission: str | None = None,
        *,
        feature: str | None = None,
        display_name: str | None = None,
        description: str = "",
    ) -> None:
        _ = description
        feature_name = self._feature_name(handler, feature)
        feature_display = display_name or self._feature_display(feature_name, trigger)
        state = self.storage.get_plugin_feature_state(self.plugin_name, feature_name)
        if not state["enabled"]:
            self.storage.update_plugin_feature_status(self.plugin_name, feature_name, "disabled")
            self.logger.info("插件小功能已禁用，跳过注册 feature=%s display=%s", feature_name, feature_display)
            return
        self.bot.command_router.add(
            cmd_type,
            handler,
            trigger,
            permission or self.Permission.users,
            plugin=self.plugin_name,
            feature=feature_name,
        )
        self.storage.update_plugin_feature_status(self.plugin_name, feature_name, "loaded")

    def _feature_name(self, handler: Callable[[Message], Any], explicit: str | None) -> str:
        if explicit:
            return explicit.strip().replace("-", "_")
        module = getattr(handler, "__module__", "") or ""
        parts = module.split(".")
        package_names = {self.plugin_name, self.plugin_package_name}
        if len(parts) >= 3 and parts[0] == "plugins" and parts[1] in package_names:
            return parts[-1].replace("-", "_")
        return getattr(handler, "__name__", "default").replace("-", "_")

    @staticmethod
    def _feature_display(feature_name: str, trigger: CommandTrigger) -> str:
        if isinstance(trigger, str) and trigger:
            return trigger
        return feature_name
