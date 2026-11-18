from __future__ import annotations

from collections.abc import Callable
from typing import Any

from robot_terminal.tui_core.app.services.dependencies import TuiBaseDependencies
from robot_terminal.tui_core.app.services.views.factory.builder import TuiViewServiceBuilder
from robot_terminal.tui_core.app.services.views.models import TuiViewServices


def create_view_services(
    *,
    base: TuiBaseDependencies,
    detail_updater: Callable[[int | None], None],
    rows_updater: Callable[[list[dict[str, Any]]], None],
    call_after_refresh: Callable[..., Any],
    log_bus: Any,
) -> TuiViewServices:
    return TuiViewServiceBuilder().build(
        base=base,
        detail_updater=detail_updater,
        rows_updater=rows_updater,
        call_after_refresh=call_after_refresh,
        log_bus=log_bus,
    )
