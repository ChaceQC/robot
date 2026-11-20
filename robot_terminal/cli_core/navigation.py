from __future__ import annotations

from collections.abc import Callable

from rich import box
from rich.console import Console
from rich.table import Table

from robot_terminal.services.database import DbManager
from robot_terminal.services.shared import BUSINESS_TABLES, EXCLUDED_TABLES, LOG_CHANNELS
from robot_terminal.tui import RobotTui


class CliTuiNavigator:
    """CLI 到 TUI 的导航控制器。"""

    def __init__(self, get_db: Callable[[], DbManager], console: Console) -> None:
        self.get_db = get_db
        self.console = console

    def show_tables(self) -> None:
        table = Table(title="可管理表", box=box.SIMPLE_HEAVY)
        table.add_column("表名", style="cyan")
        table.add_column("状态")
        for name in BUSINESS_TABLES:
            table.add_row(name, "可管理")
        for name in sorted(EXCLUDED_TABLES):
            table.add_row(name, "排除/只读")
        self.console.print(table)

    def open_table_tui(self, table_name: str) -> None:
        db = self.get_db()
        db.ensure_business_table(table_name)
        RobotTui(table_name, mode="table", db=db).run()

    def open_logs_tui(self, channel: str) -> None:
        if channel not in LOG_CHANNELS:
            raise ValueError("日志视图只支持：message、command、all")
        RobotTui(mode="logs", log_channel=channel, db=self.get_db()).run()
