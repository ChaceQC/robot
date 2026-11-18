from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from robot_core.observability import logger
from robot_core.plugins.runtime.manager import PluginManager


log = logger.get_logger("bot")


class BotPluginCoordinator:
    """Bot 插件加载与运行期同步协调服务。"""

    def __init__(self, bot: Any, plugin_dir: str | Path, *, sync_interval: float = 2.0) -> None:
        self.bot = bot
        self.plugin_dir = Path(plugin_dir)
        self.sync_interval = sync_interval
        self.manager: PluginManager | None = None
        self._last_sync = 0.0

    def load_plugins(self, plugin_dir: str | Path | None = None) -> PluginManager:
        if plugin_dir is not None:
            self.plugin_dir = Path(plugin_dir)
        self.manager = PluginManager(self.bot, self.plugin_dir)
        self.manager.load_all()
        return self.manager

    def sync_plugins(self, *, force: bool = False) -> None:
        if self.manager is None:
            return
        now = time.monotonic()
        if not force and now - self._last_sync < self.sync_interval:
            return
        self._last_sync = now
        try:
            self.manager.sync_runtime()
        except Exception as exc:
            log.exception("运行期同步插件状态失败: %s", exc)
