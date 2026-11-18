from __future__ import annotations

from collections.abc import Callable
from typing import Any

from robot_terminal.tui_core.app.refresh_facade.context import TuiAppRefreshContext
from robot_terminal.tui_core.app.refresh_facade.current import CurrentRefreshDispatcher
from robot_terminal.tui_core.app.refresh_facade.logs import LogRefreshRunner
from robot_terminal.tui_core.app.refresh_facade.status import StatusRefreshRunner
from robot_terminal.tui_core.app.refresh_facade.table import TableRefreshRunner


class TuiAppRefreshFacade:
    """TUI App 刷新入口门面。"""

    def __init__(
        self,
        *,
        services: Any,
        mode_getter: Callable[[], str],
        mode_setter: Callable[[str], None],
        table_name_getter: Callable[[], str],
        log_channel_getter: Callable[[], str],
        rows_getter: Callable[[], list[dict[str, Any]]],
        table_limit: int = 500,
    ) -> None:
        self.context = TuiAppRefreshContext(
            services=services,
            mode_getter=mode_getter,
            mode_setter=mode_setter,
            table_name_getter=table_name_getter,
            log_channel_getter=log_channel_getter,
            rows_getter=rows_getter,
            table_limit=table_limit,
        )
        self.services = services
        self.mode_getter = mode_getter
        self.mode_setter = mode_setter
        self.table_name_getter = table_name_getter
        self.log_channel_getter = log_channel_getter
        self.rows_getter = rows_getter
        self.table_limit = table_limit

    def refresh_current(self) -> None:
        CurrentRefreshDispatcher.refresh(
            self.context,
            refresh_table=self.refresh_table,
            refresh_logs=self.refresh_logs,
        )

    def refresh_table(self) -> None:
        TableRefreshRunner.refresh(self.context)

    def refresh_logs(self, *, preserve_cursor: bool = False) -> None:
        LogRefreshRunner.refresh(self.context, preserve_cursor=preserve_cursor)

    def update_status(self) -> None:
        StatusRefreshRunner.update(self.context)
