from __future__ import annotations

from dataclasses import dataclass

from robot_terminal.tui_core.app.lifecycle import TuiLifecycleController
from robot_terminal.tui_core.app.refresh_coordinator import TuiRefreshCoordinator
from robot_terminal.tui_core.detail.actions import TuiDetailActionController
from robot_terminal.tui_core.detail.view import TuiDetailViewController
from robot_terminal.tui_core.logs.row_events import TuiRowEventController
from robot_terminal.tui_core.logs.scroll import DataTableScrollController
from robot_terminal.tui_core.logs.view import TuiLogViewController
from robot_terminal.tui_core.navigation.actions import TuiNavigationActionController
from robot_terminal.tui_core.navigation.state import TuiNavigationController
from robot_terminal.tui_core.tables.renderer import DataTableRenderer
from robot_terminal.tui_core.tables.selection import TuiSelectionController
from robot_terminal.tui_core.tables.view import TuiTableViewController


@dataclass(frozen=True, slots=True)
class TuiViewServices:
    """TUI view 层服务集合。"""

    scroll_controller: DataTableScrollController
    table_renderer: DataTableRenderer
    table_order: list[str]
    log_order: list[str]
    navigation: TuiNavigationController
    navigation_actions: TuiNavigationActionController
    selection: TuiSelectionController
    row_events: TuiRowEventController
    detail_actions: TuiDetailActionController
    detail_view: TuiDetailViewController
    table_view: TuiTableViewController
    log_view: TuiLogViewController
    refresh_coordinator: TuiRefreshCoordinator
    lifecycle: TuiLifecycleController
