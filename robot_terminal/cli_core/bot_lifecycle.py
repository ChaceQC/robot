from __future__ import annotations

import threading
from typing import TYPE_CHECKING

from rich.console import Console

from robot_core.application.factory import BotServiceFactory
from robot_core.observability import logger as robot_logger
from robot_core.plugins.discovery.importer import PluginModuleImporter
from robot_terminal.services.database import DbManager

if TYPE_CHECKING:
    from robot_core.application.bot import Bot
    from robot_core.application.scheduler_admin import SchedulerAdmin


class BotLifecycleController:
    """CLI 后台 Bot 生命周期控制器。"""

    def __init__(self, console: Console) -> None:
        self.console = console
        factory = BotServiceFactory()
        self.db = DbManager(factory.open_storage(), plugin_dir=factory.config.plugin_dir)
        self.bot: Bot | None = None
        self.bot_thread: threading.Thread | None = None
        self.bot_lock = threading.RLock()

    def get_scheduler_admin(self) -> SchedulerAdmin | None:
        bot = self.bot
        return bot.scheduler_admin if bot is not None else None

    def start(self) -> None:
        with self.bot_lock:
            if self.bot_thread and self.bot_thread.is_alive():
                self.console.print("[yellow]上一轮 Bot 线程仍在运行[/yellow]")
                return

            self.console.print("[cyan]正在初始化 Bot 并加载插件...[/cyan]")
            factory = BotServiceFactory()
            config = factory.config
            storage = self.db.storage
            if config.database_path != storage.database_path:
                self.db = DbManager(factory.open_storage(), plugin_dir=config.plugin_dir)
                storage.close()
            elif config.plugin_dir != self.db.metadata_scanner.plugin_dir:
                self.db = DbManager(storage, plugin_dir=config.plugin_dir)

            bot = factory.create_bot(storage=self.db.storage)
            thread = threading.Thread(target=self._run_bot, args=(bot,), name="robot-bot", daemon=True)
            self.bot = bot
            self.bot_thread = thread
            robot_logger.set_console_enabled(False)
            thread.start()
            self.console.print("[green]Bot 已在后台启动；输入 messages 或 command 进入实时日志 TUI。[/green]")

    @staticmethod
    def _run_bot(bot: Bot) -> None:
        try:
            bot.run()
        finally:
            robot_logger.set_console_enabled(True)

    def stop(self, *, silent: bool = False) -> None:
        with self.bot_lock:
            bot = self.bot
            thread = self.bot_thread
            if bot is None or thread is None or not thread.is_alive():
                if not silent:
                    self.console.print("[yellow]Bot 未运行[/yellow]")
                self.bot = None
                self.bot_thread = None
                return

            if not silent:
                self.console.print("[cyan]正在停止 Bot...[/cyan]")
            try:
                bot.stop()
            finally:
                thread.join()
                self.bot = None
                self.bot_thread = None
            if not silent:
                self.console.print("[green]Bot 已停止[/green]")

    def restart(self) -> None:
        self.console.print("[cyan]正在重新读取配置和插件代码并重启 Bot...[/cyan]")
        self.stop(silent=True)
        PluginModuleImporter.invalidate_cache(self.db.metadata_scanner.plugin_dir)
        self.start()

    def status(self) -> None:
        with self.bot_lock:
            bot = self.bot
            thread = self.bot_thread
            if bot is None or thread is None:
                self.console.print("[yellow]Bot 状态：未启动[/yellow]")
                return
            if thread.is_alive() and bot.running:
                self.console.print("[green]Bot 状态：运行中[/green]")
            elif thread.is_alive():
                self.console.print("[yellow]Bot 状态：线程存在，正在连接或退出[/yellow]")
            else:
                self.console.print("[red]Bot 状态：已停止[/red]")

    def shutdown(self) -> None:
        if self.bot_thread and self.bot_thread.is_alive():
            self.console.print("[cyan]退出 CLI 前停止后台 Bot...[/cyan]")
        try:
            self.stop(silent=True)
        finally:
            self.db.storage.close()
