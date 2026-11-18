from __future__ import annotations

from collections.abc import Callable
from typing import Any

from robot_terminal.presenters.logs import LogPresenter
from robot_terminal.tui_core.app.widgets import SingleClickDataTable
from robot_terminal.tui_core.logs.scroll import DataTableScrollController
from robot_terminal.tui_core.logs.state import LogRenderState
from robot_terminal.tui_core.logs.view.cursor import LogCursorDetailSynchronizer
from robot_terminal.tui_core.logs.view.loader import LogRowsLoader
from robot_terminal.tui_core.logs.view.render import LogRefreshRenderer
from robot_terminal.tui_core.tables.renderer import DataTableRenderer


class TuiLogViewController:
    """日志视图刷新控制器门面。"""

    def __init__(
        self,
        *,
        log_presenter: LogPresenter,
        log_state: LogRenderState,
        table_renderer: DataTableRenderer,
        scroll_controller: DataTableScrollController,
        log_bus: Any,
        detail_updater: Callable[[int | None], None],
        rows_updater: Callable[[list[dict[str, Any]]], None] | None = None,
        call_after_refresh: Callable[..., Any],
    ) -> None:
        self.log_presenter = log_presenter
        self.log_state = log_state
        self.table_renderer = table_renderer
        self.scroll_controller = scroll_controller
        self.log_bus = log_bus
        self.detail_updater = detail_updater
        self.rows_updater = rows_updater
        self.call_after_refresh = call_after_refresh
        self.loader = LogRowsLoader(log_presenter=log_presenter, log_bus=log_bus)
        self.refresh_renderer = LogRefreshRenderer(
            log_state=log_state,
            table_renderer=table_renderer,
            can_append_rows=log_presenter.can_append_rows,
        )
        self.cursor_synchronizer = LogCursorDetailSynchronizer(
            log_state=log_state,
            scroll_controller=scroll_controller,
            detail_updater=detail_updater,
            call_after_refresh=call_after_refresh,
        )

    def refresh(
        self,
        *,
        data: SingleClickDataTable,
        log_channel: str,
        current_rows: list[dict[str, Any]],
        log_limit: int,
    ) -> list[dict[str, Any]]:
        self.refresh_renderer.configure_table(data)
        same_channel = self.log_state.same_channel(log_channel)
        horizontal_scroll_x = self.scroll_controller.current_horizontal_scroll(data) if same_channel else None
        default_to_message_column = not same_channel

        snapshot = self.loader.load(log_channel=log_channel, log_limit=log_limit)
        changed = self.refresh_renderer.apply(data=data, log_channel=log_channel, snapshot=snapshot)

        if self.rows_updater is not None:
            self.rows_updater(snapshot.rows)

        self.sync_cursor_and_detail(
            data,
            rows=snapshot.rows,
            changed=changed,
            horizontal_scroll_x=horizontal_scroll_x,
            default_to_message_column=default_to_message_column,
        )
        return snapshot.rows

    def sync_cursor_and_detail(
        self,
        data: SingleClickDataTable,
        *,
        rows: list[dict[str, Any]],
        changed: bool,
        horizontal_scroll_x: float | None = None,
        default_to_message_column: bool = False,
    ) -> None:
        self.cursor_synchronizer.sync(
            data,
            rows=rows,
            changed=changed,
            horizontal_scroll_x=horizontal_scroll_x,
            default_to_message_column=default_to_message_column,
        )
