from __future__ import annotations

import importlib
import sys
from typing import Any

from robot_core.observability import logger as robot_logger


class BotClassImporter:
    """Bot 类动态导入策略。"""

    @staticmethod
    def import_bot_class() -> type[Any]:
        module = importlib.import_module("robot_core.application.bot")
        return module.Bot


class NapCatReplyBinder:
    """NapCat Reply 代理绑定策略。"""

    @staticmethod
    def bind(bot: Any) -> None:
        import robot_napcat.api.utils as napcat_utils

        napcat_utils.bind_reply(bot.reply)


class BotRuntimeReloader:
    """Bot / NapCat / 插件运行时模块重载策略。"""

    protected_modules = {
        "robot_core.observability.logger",
        "robot_core.observability.logger.events",
        "robot_core.observability.logger.filters",
        "robot_core.observability.logger.formatters",
        "robot_core.observability.logger.handlers",
        "robot_core.observability.logger.setup",
        "robot_core.foundation.paths",
    }

    reload_prefixes = (
        "robot_core.",
        "robot_napcat",
        "plugins",
        "robot_plugin_",
    )

    def reload(self) -> list[str]:
        importlib.invalidate_caches()
        removed: list[str] = []
        for name in list(sys.modules):
            if name in self.protected_modules:
                continue
            if name == "plugins" or name.startswith(self.reload_prefixes):
                sys.modules.pop(name, None)
                removed.append(name)
        robot_logger.configure()
        return removed
