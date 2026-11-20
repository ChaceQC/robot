from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widgets import Footer, Header, Static

from robot_terminal.services.shared.formatting import fmt_ts
from robot_terminal.tui_core.app.widgets import SingleClickDataTable

if TYPE_CHECKING:
    from plugins.scheduler.services.task_presenter import TaskSummary
    from robot_core.application.scheduler_admin import SchedulerAction, SchedulerAdmin


_UNAVAILABLE = "在线调度服务不可用。返回 CLI 后可用 table scheduled_state 查看快照。"


class _SchedulerTable(SingleClickDataTable):
    single_click_select = True

    def action_cursor_up(self) -> None:
        if self.show_cursor:
            super().action_cursor_up()
        else:
            self.show_cursor = True

    def action_cursor_down(self) -> None:
        if self.show_cursor:
            super().action_cursor_down()
        else:
            self.show_cursor = True

    def on_single_click_data_table_row_clicked(self, event: SingleClickDataTable.RowClicked) -> None:
        self.move_cursor(row=event.cursor_row)
        self.show_cursor = True


class SchedulerTui(App[None]):
    TITLE = "在线定时任务"
    ENABLE_COMMAND_PALETTE = False
    CSS = """
    _SchedulerTable { height: 1fr; }
    #scheduler-status { height: auto; padding: 0 1; }
    """
    BINDINGS = [
        Binding("p", "manage('pause')", "暂停"),
        Binding("u", "manage('resume')", "恢复"),
        Binding("d", "manage('delete')", "删除"),
        Binding("r", "refresh_tasks", "刷新"),
        Binding("q", "quit", "返回", key_display="Q/Esc"),
        Binding("escape", "quit", "返回", show=False),
    ]

    def __init__(self, get_admin: Callable[[], SchedulerAdmin | None]) -> None:
        super().__init__()
        self._get_admin = get_admin
        self._tasks: tuple[TaskSummary, ...] | None = None

    def compose(self) -> ComposeResult:
        yield Header()
        yield _SchedulerTable(cursor_type="row", show_cursor=False)
        yield Static(_UNAVAILABLE, id="scheduler-status", markup=False)
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one(_SchedulerTable)
        table.add_columns("ID", "执行方式", "状态", "执行次数", "下次执行")
        table.focus()
        self.action_refresh_tasks()
        self.set_interval(2, self.action_refresh_tasks)

    def _selected_task_id(self, table: _SchedulerTable) -> int | None:
        if self._tasks and table.show_cursor:
            return self._tasks[table.cursor_row].task_id
        return None

    def action_refresh_tasks(self) -> None:
        admin = self._get_admin()
        tasks = admin.list_tasks() if admin is not None else None
        if tasks == self._tasks:
            return

        table = self.query_one(_SchedulerTable)
        selected_id = self._selected_task_id(table)
        table.clear()
        selected_row = None
        for row, task in enumerate(tasks or ()):
            count = task.count if task.count is not None else "∞"
            next_run = fmt_ts(task.next_run) if task.status == "ACTIVE" and task.next_run is not None else "暂无"
            table.add_row(task.task_id, task.schedule, task.status, f"{task.executions}/{count}", next_run)
            if task.task_id == selected_id:
                selected_row = row

        self._tasks = tasks
        table.show_cursor = selected_row is not None
        if selected_row is not None:
            table.move_cursor(row=selected_row)

        if tasks is None:
            status = _UNAVAILABLE
        elif not tasks:
            status = "在线调度服务可用，暂无定时任务。"
        else:
            status = f"在线调度服务可用，共 {len(tasks)} 条任务。按方向键或单击选择。"
        self.query_one("#scheduler-status", Static).update(status)

    def action_manage(self, action: SchedulerAction) -> None:
        task_id = self._selected_task_id(self.query_one(_SchedulerTable))
        if task_id is None:
            message = _UNAVAILABLE if self._tasks is None else "请先选择一条任务。"
            self.notify(message, severity="warning")
            return

        admin = self._get_admin()
        result = admin.apply(action, task_id) if admin is not None else None
        self.action_refresh_tasks()
        label = {"pause": "暂停", "resume": "恢复", "delete": "删除"}[action]
        if result is None:
            self.notify(_UNAVAILABLE, severity="warning")
        elif result:
            self.notify(f"任务 #{task_id} 已{label}。")
        else:
            self.notify(f"无法{label}任务 #{task_id}。任务可能已移除或处于其他状态。", severity="warning")
