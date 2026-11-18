from __future__ import annotations

from collections.abc import Iterable

from rich import box
from rich.table import Table


class CliHelpPresenter:
    """CLI 帮助表展示模型。"""

    @staticmethod
    def table(command_descriptions: Iterable[tuple[str, str]]) -> Table:
        table = Table(title="帮助", box=box.ROUNDED)
        table.add_column("命令", style="cyan", no_wrap=True)
        table.add_column("说明")
        for cmd, desc in command_descriptions:
            table.add_row(cmd, desc)
        return table
