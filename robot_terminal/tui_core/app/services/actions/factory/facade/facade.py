from __future__ import annotations

from typing import Any

from robot_terminal.services.database import DbManager
from robot_terminal.tui_core.app.services.actions.factory.builder import TuiActionServiceBuilder
from robot_terminal.tui_core.app.services.actions.models import TuiActionServices
from robot_terminal.tui_core.app.widget_resolver import WidgetQuery


def create_action_services(
    *,
    db: DbManager,
    log_bus: Any,
    query_one: WidgetQuery,
) -> TuiActionServices:
    return TuiActionServiceBuilder().build(
        db=db,
        log_bus=log_bus,
        query_one=query_one,
    )
