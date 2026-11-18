from __future__ import annotations

from robot_terminal.tui_core.app.refresh_facade.context import TuiAppRefreshContext


class StatusRefreshRunner:
    """状态栏刷新执行器。"""

    @staticmethod
    def update(context: TuiAppRefreshContext) -> None:
        context.services.refresh_coordinator.update_status(
            status_widget=context.services.widget_resolver.status(),
            mode=context.mode_getter(),
        )
