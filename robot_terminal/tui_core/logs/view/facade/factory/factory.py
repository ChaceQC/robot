from __future__ import annotations

from collections.abc import Callable
from typing import Any

from robot_core.observability import logger as robot_logger
from robot_terminal.presenters.logs import LogPresenter
from robot_terminal.tui_core.logs.scroll import DataTableScrollController
from robot_terminal.tui_core.logs.state import LogRenderState
from robot_terminal.tui_core.logs.view.facade.controller import TuiLogViewController
from robot_terminal.tui_core.tables.renderer import DataTableRenderer


def create_default_log_view_controller(
    *,
    log_presenter: LogPresenter,
    log_state: LogRenderState,
    table_renderer: DataTableRenderer,
    scroll_controller: DataTableScrollController,
    detail_updater: Callable[[int | None], None],
    rows_updater: Callable[[list[dict[str, Any]]], None] | None = None,
    call_after_refresh: Callable[..., Any],
) -> TuiLogViewController:
    return TuiLogViewController(
        log_presenter=log_presenter,
        log_state=log_state,
        table_renderer=table_renderer,
        scroll_controller=scroll_controller,
        log_bus=robot_logger.log_bus,
        detail_updater=detail_updater,
        rows_updater=rows_updater,
        call_after_refresh=call_after_refresh,
    )
