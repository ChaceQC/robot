from __future__ import annotations

import threading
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
        self._stop_requested = threading.Event()
        self._lifecycle_lock = threading.Lock()
        self._sync_thread: threading.Thread | None = None

    def load_plugins(self, plugin_dir: str | Path | None = None) -> PluginManager:
        if plugin_dir is not None:
            self.plugin_dir = Path(plugin_dir)
        self.manager = PluginManager(self.bot, self.plugin_dir)
        self.manager.load_all()
        return self.manager

    def start(self) -> None:
        with self._lifecycle_lock:
            if self.manager is None or self._stop_requested.is_set() or self._sync_thread is not None:
                return
            self.manager.start()
            self._sync_thread = threading.Thread(
                target=self._sync_loop, args=(self.manager,), name="robot-plugin-sync", daemon=True,
            )
            self._sync_thread.start()

    def _sync_loop(self, manager: PluginManager) -> None:
        while not self._stop_requested.wait(self.sync_interval):
            try:
                manager.sync_runtime()
            except Exception as exc:
                log.exception("运行期同步插件状态失败: %s", exc)

    def shutdown(self) -> None:
        with self._lifecycle_lock:
            if self._stop_requested.is_set():
                return
            self._stop_requested.set()
            if self._sync_thread is not None:
                self._sync_thread.join()
                self._sync_thread = None
            if self.manager is not None:
                self.manager.shutdown()
