from __future__ import annotations

from collections.abc import Callable
from typing import Any

from textual.widgets import DataTable

from robot_terminal.tui_core.logs.scroll.metrics import DataTableScrollMetrics


class DataTableScrollController:
    """Textual DataTable 滚动恢复控制器。"""

    def __init__(self, *, metrics: DataTableScrollMetrics | None = None) -> None:
        self.metrics = metrics or DataTableScrollMetrics()

    @staticmethod
    def current_horizontal_scroll(data: DataTable) -> float:
        return DataTableScrollMetrics.current_horizontal_scroll(data)

    @staticmethod
    def message_column_scroll_x(data: DataTable) -> float:
        return DataTableScrollMetrics.message_column_scroll_x(data)

    def restore_horizontal_scroll(
        self,
        data: DataTable,
        schedule_after_refresh: Callable[[Callable[[], Any]], Any],
        scroll_x: float | None,
        *,
        default_to_message_column: bool = False,
    ) -> None:
        def desired_scroll_x() -> float | None:
            if scroll_x is not None:
                return float(scroll_x)
            if default_to_message_column:
                return self.metrics.message_column_scroll_x(data)
            return None

        def restore() -> None:
            wanted_x = desired_scroll_x()
            if wanted_x is None:
                return
            try:
                max_x = float(getattr(data, "max_scroll_x", wanted_x) or wanted_x)
            except Exception:
                max_x = wanted_x
            target_x = max(0.0, min(float(wanted_x), max_x))
            try:
                data.scroll_to(x=target_x, animate=False, immediate=True, force=True)
            except TypeError:
                data.scroll_to(x=target_x, animate=False)

        restore()
        schedule_after_refresh(restore)

    def restore_vertical_cursor_scroll(
        self,
        data: DataTable,
        schedule_after_refresh: Callable[[Callable[[], Any]], Any],
    ) -> None:
        """立即把日志表纵向视口同步到当前 cursor 行。

        DataTable.clear() 会把 scroll_y 重置到 0；大量日志重建时，如果依赖
        DataTable.move_cursor(scroll=True)，Textual 会等下一次 refresh 后再滚动，
        用户就会看到从顶部滑到底部的过程。这里在当前刷新流程内先同步结算
        DataTable 尺寸，再无动画滚到当前 cursor，避免暴露顶部中间态。
        """

        def restore() -> None:
            self._settle_pending_dimensions(data)
            try:
                data._scroll_cursor_into_view(animate=False)  # noqa: SLF001
            except Exception:
                try:
                    data.scroll_to(
                        y=getattr(data, "max_scroll_y", 0),
                        animate=False,
                        immediate=True,
                        force=True,
                    )
                except TypeError:
                    data.scroll_to(y=getattr(data, "max_scroll_y", 0), animate=False)

        restore()
        schedule_after_refresh(restore)

    @staticmethod
    def _settle_pending_dimensions(data: DataTable) -> None:
        """同步结算 DataTable 内部待更新尺寸。"""

        if not getattr(data, "_require_update_dimensions", False):
            return

        try:
            updated_cells = getattr(data, "_updated_cells", None)
            if updated_cells:
                cells = updated_cells.copy()
                updated_cells.clear()
                data._update_column_widths(cells)  # noqa: SLF001

            new_rows = getattr(data, "_new_rows", None)
            rows = new_rows.copy() if new_rows is not None else set()
            data._update_dimensions(rows)  # noqa: SLF001
            if new_rows is not None:
                new_rows.clear()
            data._require_update_dimensions = False  # noqa: SLF001
        except Exception:
            # 保留 Textual 原本的 idle 更新兜底，避免内部 API 变化时破坏表格。
            data._require_update_dimensions = True  # noqa: SLF001
