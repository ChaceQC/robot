from __future__ import annotations

from collections.abc import Callable
from typing import Any

from robot_terminal.services.database import DbManager
from robot_terminal.tui_core.app.services.actions import create_action_services
from robot_terminal.tui_core.app.services.dependencies import create_base_dependencies
from robot_terminal.tui_core.app.services.facade.assembler import TuiServicesAssembler
from robot_terminal.tui_core.app.services.models import TuiServices
from robot_terminal.tui_core.app.services.views import create_view_services
from robot_terminal.tui_core.app.widget_resolver import WidgetQuery


class TuiDefaultServicesCreator:
    """Robot TUI 默认服务集合创建器。"""

    def create(
        self,
        *,
        db: DbManager,
        query_one: WidgetQuery,
        detail_updater: Callable[[int | None], None],
        rows_updater: Callable[[list[dict[str, Any]]], None],
        call_after_refresh: Callable[..., Any],
        log_bus: Any,
    ) -> TuiServices:
        base = create_base_dependencies(db)
        actions = create_action_services(
            db=base.db,
            log_bus=log_bus,
            query_one=query_one,
        )
        views = create_view_services(
            base=base,
            detail_updater=detail_updater,
            rows_updater=rows_updater,
            call_after_refresh=call_after_refresh,
            log_bus=log_bus,
        )
        return TuiServicesAssembler().assemble(base=base, actions=actions, views=views)
