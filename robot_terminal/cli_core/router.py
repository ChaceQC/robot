from __future__ import annotations

import os
import shlex
from typing import Callable

from rich.console import Console

from robot_terminal.cli_core.bot_lifecycle import BotLifecycleController
from robot_terminal.cli_core.navigation import CliTuiNavigator


class CliCommandRouter:
    """持续 CLI 命令路由器。"""

    def __init__(
        self,
        *,
        console: Console,
        bot_controller: BotLifecycleController,
        navigator: CliTuiNavigator,
        help_action: Callable[[], None],
    ) -> None:
        self.console = console
        self.bot_controller = bot_controller
        self.navigator = navigator
        self.help_action = help_action

    def dispatch(self, line: str) -> bool:
        args = shlex.split(line)
        if not args:
            return True
        cmd = args[0].lower()
        if cmd in {"quit", "exit"}:
            self.require_no_args(args, cmd)
            self.console.print("[yellow]退出[/yellow]")
            return False
        handlers: dict[str, Callable[[list[str]], None]] = {
            "help": self._help,
            "clear": self._clear,
            "start": self._start,
            "stop": self._stop,
            "restart": self._restart,
            "status": self._status,
            "messages": self._messages,
            "command": self._command,
            "plugin": self._plugin,
            "tables": self._tables,
            "table": self._table,
        }
        handler = handlers.get(cmd)
        if handler is None:
            self.console.print(f"[red]未知命令：{cmd}[/red]")
            return True
        handler(args)
        return True

    def _help(self, args: list[str]) -> None:
        self.require_no_args(args, "help")
        self.help_action()

    def _clear(self, args: list[str]) -> None:
        self.require_no_args(args, "clear")
        os.system("cls" if os.name == "nt" else "clear")

    def _start(self, args: list[str]) -> None:
        self.require_no_args(args, "start")
        self.bot_controller.start()

    def _stop(self, args: list[str]) -> None:
        self.require_no_args(args, "stop")
        self.bot_controller.stop()

    def _restart(self, args: list[str]) -> None:
        self.require_no_args(args, "restart")
        self.bot_controller.restart()

    def _status(self, args: list[str]) -> None:
        self.require_no_args(args, "status")
        self.bot_controller.status()

    def _messages(self, args: list[str]) -> None:
        self.require_no_args(args, "messages")
        self.navigator.open_logs_tui("message")

    def _command(self, args: list[str]) -> None:
        self.require_no_args(args, "command")
        self.navigator.open_logs_tui("command")

    def _plugin(self, args: list[str]) -> None:
        self.require_no_args(args, "plugin")
        self.navigator.open_table_tui("plugin_state")

    def _tables(self, args: list[str]) -> None:
        self.require_no_args(args, "tables")
        self.navigator.show_tables()

    def _table(self, args: list[str]) -> None:
        self.require(args[1:], 1, "table <表名>")
        if len(args) > 2:
            raise ValueError("用法：table <表名>")
        self.navigator.open_table_tui(args[1])

    @staticmethod
    def require(args: list[str], n: int, usage: str) -> None:
        if len(args) < n:
            raise ValueError(f"用法：{usage}")

    @staticmethod
    def require_no_args(args: list[str], usage: str) -> None:
        if len(args) != 1:
            raise ValueError(f"用法：{usage}")
