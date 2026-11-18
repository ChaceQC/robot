from __future__ import annotations

from dataclasses import dataclass

from robot_terminal.presenters.logs import LogPresenter
from robot_terminal.presenters.tables import TablePresenter
from robot_terminal.services.database import DbManager
from robot_terminal.tui_core.logs.state import LogRenderState


@dataclass(frozen=True, slots=True)
class TuiBaseDependencies:
    """TUI 基础依赖集合。"""

    db: DbManager
    log_presenter: LogPresenter
    table_presenter: TablePresenter
    log_state: LogRenderState
