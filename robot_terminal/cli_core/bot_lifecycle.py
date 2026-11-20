from __future__ import annotations

import threading
from typing import Any

from rich.console import Console

from robot_core.observability import logger as robot_logger
from robot_terminal.cli_core.runtime import BotClassImporter, BotRuntimeReloader, NapCatReplyBinder


class BotLifecycleController:
    """CLI 后台 Bot 生命周期控制器。"""

    def __init__(
        self,
        console: Console,
        *,
        importer: BotClassImporter | None = None,
        reply_binder: NapCatReplyBinder | None = None,
        runtime_reloader: BotRuntimeReloader | None = None,
    ) -> None:
        self.console = console
        self.importer = importer or BotClassImporter()
        self.reply_binder = reply_binder or NapCatReplyBinder()
        self.runtime_reloader = runtime_reloader or BotRuntimeReloader()
        self.bot: Any | None = None
        self.bot_thread: threading.Thread | None = None
        self.bot_lock = threading.RLock()

    def start(self) -> None:
        with self.bot_lock:
            if self.bot_thread and self.bot_thread.is_alive():
                self.console.print("[yellow]上一轮 Bot 线程仍在运行[/yellow]")
                return

            robot_logger.set_console_enabled(False)
            self.console.print("[cyan]正在初始化 Bot 并加载插件...[/cyan]")
            try:
                bot_cls = self.importer.import_bot_class()
                bot = bot_cls()
                self.reply_binder.bind(bot)
                robot_logger.set_console_enabled(False)
                with self.console.status("[green]加载插件中...[/green]"):
                    bot.load_plugins()
            except Exception:
                robot_logger.set_console_enabled(True)
                raise

            thread = threading.Thread(target=bot.run, name="robot-bot", daemon=True)
            self.bot = bot
            self.bot_thread = thread
            thread.start()
            self.console.print("[green]Bot 已在后台启动；输入 messages 或 command 进入实时日志 TUI。[/green]")

    def stop(self, *, silent: bool = False) -> None:
        with self.bot_lock:
            bot = self.bot
            thread = self.bot_thread
            if bot is None or thread is None or not thread.is_alive():
                robot_logger.set_console_enabled(True)
                if not silent:
                    self.console.print("[yellow]Bot 未运行[/yellow]")
                self.bot = None
                self.bot_thread = None
                return

            if not silent:
                self.console.print("[cyan]正在停止 Bot...[/cyan]")
            bot.stop()
            thread.join(timeout=5)
            if thread.is_alive():
                if not silent:
                    self.console.print("[yellow]Bot 停止请求已发送，但线程仍在退出中[/yellow]")
            else:
                self.bot = None
                self.bot_thread = None
                robot_logger.set_console_enabled(True)
                if not silent:
                    self.console.print("[green]Bot 已停止[/green]")

    def restart(self) -> None:
        self.console.print("[cyan]正在重启 Bot，并重新加载 bot/插件代码...[/cyan]")
        self.stop(silent=True)
        if self.bot_thread is not None:
            self.console.print("[yellow]Bot 仍在退出中，等待停止后再重启[/yellow]")
            return
        self.runtime_reloader.reload()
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
            self.stop(silent=True)
