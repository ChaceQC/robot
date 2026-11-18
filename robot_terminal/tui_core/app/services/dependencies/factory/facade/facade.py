from __future__ import annotations

from robot_terminal.tui_core.app.services.dependencies.factory.builder import TuiBaseDependencyBuilder
from robot_terminal.tui_core.app.services.dependencies.models import TuiBaseDependencies


def create_base_dependencies() -> TuiBaseDependencies:
    return TuiBaseDependencyBuilder().build()
