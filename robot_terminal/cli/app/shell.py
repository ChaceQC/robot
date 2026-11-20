from __future__ import annotations

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import NestedCompleter
from prompt_toolkit.history import FileHistory
from rich.panel import Panel

from robot_core.foundation.paths import BASE_DIR
from robot_terminal.cli.app.console import console
from robot_terminal.cli_core.bot_lifecycle import BotLifecycleController
from robot_terminal.cli_core.navigation import CliTuiNavigator
from robot_terminal.cli_core.router import CliCommandRouter
from robot_terminal.presenters.cli import CliPresenter
from robot_terminal.services.database import DbManager


class RobotShell:
    def __init__(self) -> None:
        self.bot_controller = BotLifecycleController(console)
        self.navigator = CliTuiNavigator(lambda: self.db, console)
        self.presenter = CliPresenter()
        self.router = CliCommandRouter(
            console=console,
            bot_controller=self.bot_controller,
            navigator=self.navigator,
            help_action=self.help,
        )
        self.history_path = BASE_DIR / "output" / ".robot_cli_history"
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        self.command_names = self.presenter.command_names
        self.session: PromptSession | None = None

    @property
    def db(self) -> DbManager:
        return self.bot_controller.db

    def get_session(self) -> PromptSession:
        if self.session is None:
            self.session = PromptSession(
                history=FileHistory(str(self.history_path)),
                completer=NestedCompleter.from_nested_dict(self.presenter.completer_tree()),
                bottom_toolbar=self.command_hint,
            )
        return self.session

    def banner(self) -> None:
        console.print(
            Panel(
                self.presenter.banner_body(),
                title="启动",
                border_style="white",
            )
        )
        self.help()

    def help(self) -> None:
        console.print(self.presenter.help_table())

    def command_hint(self) -> str:
        text = self.session.default_buffer.text if self.session is not None else ""
        return self.presenter.command_hint(text)

    def run(self, initial_commands: list[str] | None = None) -> None:
        try:
            self.banner()
            for line in initial_commands or []:
                if not self.dispatch_safely(line):
                    return
            while True:
                try:
                    line = self.get_session().prompt("robot> ")
                except (EOFError, KeyboardInterrupt):
                    console.print("\n[yellow]退出[/yellow]")
                    return
                line = line.strip()
                if not line:
                    continue
                if not self.dispatch_safely(line):
                    return
        finally:
            self.shutdown()

    def dispatch_safely(self, line: str) -> bool:
        try:
            return self.handle(line)
        except Exception as exc:
            console.print(f"[red]错误：{exc}[/red]")
            return True

    def handle(self, line: str) -> bool:
        return self.router.dispatch(line)

    def shutdown(self) -> None:
        self.bot_controller.shutdown()
