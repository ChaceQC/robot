from __future__ import annotations

from rich.table import Table

from robot_terminal.presenters.cli.banner import CliBannerPresenter
from robot_terminal.presenters.cli.commands import CLI_COMMAND_DESCRIPTIONS, CLI_COMMAND_HINTS, CLI_COMMAND_NAMES
from robot_terminal.presenters.cli.completion import CliCompletionPresenter
from robot_terminal.presenters.cli.help_view import CliHelpPresenter
from robot_terminal.presenters.cli.hints import CliHintPresenter


class CliPresenter:
    """CLI 展示模型门面。"""

    command_names = CLI_COMMAND_NAMES
    command_descriptions = CLI_COMMAND_DESCRIPTIONS
    command_hints = CLI_COMMAND_HINTS

    @classmethod
    def completer_tree(cls) -> dict[str, object]:
        return CliCompletionPresenter.tree()

    @classmethod
    def help_table(cls) -> Table:
        return CliHelpPresenter.table(cls.command_descriptions)

    @classmethod
    def command_hint(cls, text: str) -> str:
        return CliHintPresenter.hint(
            text,
            command_names=cls.command_names,
            command_hints=cls.command_hints,
        )

    @staticmethod
    def banner_body() -> str:
        return CliBannerPresenter.body()
