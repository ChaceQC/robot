from __future__ import annotations

from robot_terminal.tui_core.app.refresh_coordinator.protocols import RefreshTextWidget


class RefreshTitleController:
    """TUI 刷新标题控制器。"""

    @staticmethod
    def update_table_title(*, title_widget: RefreshTextWidget, table_name: str) -> None:
        title_widget.update(f"Robot SQLite TUI - {table_name}")

    @staticmethod
    def update_log_title(*, title_widget: RefreshTextWidget, log_channel: str) -> None:
        title_widget.update(f"Robot Logs TUI - {log_channel}")
