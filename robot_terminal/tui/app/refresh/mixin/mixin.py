from __future__ import annotations

from robot_terminal.tui.app.refresh.actions import RuntimeRefreshActionInvoker
from robot_terminal.tui.app.refresh.detail import RuntimeDetailRenderer
from robot_terminal.tui.app.refresh.facade import RuntimeRefreshFacadeAdapter


class RobotTuiRefreshMixin:
    """刷新和详情渲染入口。"""

    def refresh_current(self) -> None:
        RuntimeRefreshFacadeAdapter.refresh_current(self)

    def refresh_table(self) -> None:
        RuntimeRefreshFacadeAdapter.refresh_table(self)

    def refresh_logs(self, *, preserve_cursor: bool = False) -> None:
        RuntimeRefreshFacadeAdapter.refresh_logs(self, preserve_cursor=preserve_cursor)

    def update_status(self) -> None:
        RuntimeRefreshFacadeAdapter.update_status(self)

    def update_detail(self, idx: int | None = None) -> None:
        RuntimeDetailRenderer.update_detail(self, idx)

    def action_refresh(self) -> None:
        RuntimeRefreshActionInvoker.refresh(self)
