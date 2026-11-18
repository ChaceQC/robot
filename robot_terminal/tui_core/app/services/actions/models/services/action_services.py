from __future__ import annotations

from dataclasses import dataclass

from robot_terminal.tui_core.actions.context import TuiActionContextFactory
from robot_terminal.tui_core.actions.controllers import LogActionController, TableActionController
from robot_terminal.tui_core.actions.coordinator import TuiActionCoordinator
from robot_terminal.tui_core.app.widget_resolver import TuiWidgetResolver


@dataclass(frozen=True, slots=True)
class TuiActionServices:
    """TUI action 层服务集合。"""

    table_actions: TableActionController
    log_actions: LogActionController
    action_contexts: TuiActionContextFactory
    widget_resolver: TuiWidgetResolver
    action_coordinator: TuiActionCoordinator
