from __future__ import annotations

from robot_terminal.tui_core.app.refresh_facade.context import TuiAppRefreshContext


class TableRefreshRunner:
    """业务表视图刷新执行器。"""

    @staticmethod
    def refresh(context: TuiAppRefreshContext) -> None:
        context.mode_setter("table")
        widgets = context.services.widget_resolver.main()
        context.services.refresh_coordinator.refresh_table(
            title_widget=widgets.title,
            status_widget=widgets.status,
            data=widgets.data,
            table_name=context.table_name_getter(),
            limit=context.table_limit,
        )
