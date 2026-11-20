from __future__ import annotations

from robot_terminal.tui_core.navigation.actions import TuiNavigationActionResult


class RuntimeNavigationResultApplier:
    """RobotTui runtime navigation action 结果应用器。"""

    @staticmethod
    def apply(app: object, result: TuiNavigationActionResult) -> None:
        app.apply_navigation_state(result.state)
        app.refresh_bindings()
        if result.refresh == "current":
            app.refresh_current()
        elif result.refresh == "table":
            app.refresh_table()
        elif result.refresh == "logs":
            app.refresh_logs()
