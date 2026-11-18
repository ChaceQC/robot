from __future__ import annotations

from robot_terminal.presenters.logs import LogPresenter
from robot_terminal.presenters.tables import TablePresenter
from robot_terminal.services.database import DbManager
from robot_terminal.tui_core.app.services.dependencies.models import TuiBaseDependencies
from robot_terminal.tui_core.logs.state import LogRenderState


class TuiBaseDependencyBuilder:
    """TUI 基础依赖装配器。"""

    def build(self) -> TuiBaseDependencies:
        return TuiBaseDependencies(
            db=self.create_db(),
            log_presenter=self.create_log_presenter(),
            table_presenter=self.create_table_presenter(),
            log_state=self.create_log_state(),
        )

    def create_db(self) -> DbManager:
        return DbManager()

    def create_log_presenter(self) -> LogPresenter:
        return LogPresenter()

    def create_table_presenter(self) -> TablePresenter:
        return TablePresenter()

    def create_log_state(self) -> LogRenderState:
        return LogRenderState()
