from __future__ import annotations

from robot_terminal.tui_core.app.refresh_facade.context import TuiAppRefreshContext


class LogRefreshRunner:
    """日志视图刷新执行器。"""

    @staticmethod
    def refresh(context: TuiAppRefreshContext, *, preserve_cursor: bool = False) -> None:
        _ = preserve_cursor
        context.mode_setter("logs")
        widgets = context.services.widget_resolver.main()
        context.services.refresh_coordinator.refresh_logs(
            title_widget=widgets.title,
            status_widget=widgets.status,
            data=widgets.data,
            log_channel=context.log_channel_getter(),
            current_rows=context.rows_getter(),
            log_limit=context.services.log_limit,
        )
