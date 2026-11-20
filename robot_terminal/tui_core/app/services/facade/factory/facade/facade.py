from __future__ import annotations

from collections.abc import Callable
from typing import Any

from robot_terminal.services.database import DbManager
from robot_terminal.tui_core.app.services.facade.factory.creator import TuiDefaultServicesCreator
from robot_terminal.tui_core.app.services.models import TuiServices
from robot_terminal.tui_core.app.widget_resolver import WidgetQuery


def create_default_tui_services(
    *,
    db: DbManager,
    query_one: WidgetQuery,
    detail_updater: Callable[[int | None], None],
    rows_updater: Callable[[list[dict[str, Any]]], None],
    call_after_refresh: Callable[..., Any],
    log_bus: Any,
) -> TuiServices:
    """创建 Robot TUI 默认服务集合。"""

    return TuiDefaultServicesCreator().create(
        db=db,
        query_one=query_one,
        detail_updater=detail_updater,
        rows_updater=rows_updater,
        call_after_refresh=call_after_refresh,
        log_bus=log_bus,
    )
