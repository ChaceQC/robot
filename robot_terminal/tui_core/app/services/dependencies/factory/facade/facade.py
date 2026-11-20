from __future__ import annotations

from robot_terminal.services.database import DbManager
from robot_terminal.tui_core.app.services.dependencies.factory.builder import TuiBaseDependencyBuilder
from robot_terminal.tui_core.app.services.dependencies.models import TuiBaseDependencies


def create_base_dependencies(db: DbManager) -> TuiBaseDependencies:
    return TuiBaseDependencyBuilder().build(db)
