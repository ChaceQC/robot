from __future__ import annotations

from robot_terminal.services.database import DbManager
from robot_terminal.tui_core.logs.state import LogRenderState
from robot_terminal.tui_core.tables.renderer import DataTableRenderer
from robot_terminal.tui_core.tables.view.facade.controller import TuiTableViewController


def create_default_table_view_controller(
    *,
    db: DbManager,
    log_state: LogRenderState,
    table_renderer: DataTableRenderer,
) -> TuiTableViewController:
    return TuiTableViewController(db=db, log_state=log_state, table_renderer=table_renderer)
