from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from plugins.scheduler.services.task_models import ScheduledTask, TaskType


@dataclass(frozen=True, slots=True)
class TaskSummary:
    task_id: int
    schedule: str
    status: str
    executions: int
    count: int | None
    next_run: float | None


def format_task_list(tasks: tuple[TaskSummary, ...]) -> str:
    if not tasks:
        return "没有定时任务。\n"

    result = "定时任务列表:\n"
    for task in tasks:
        result += (
            f"ID: {task.task_id} | {task.schedule} | 状态: {task.status} | "
            f"执行次数: {_count_info(task.executions, task.count)} | 下次执行: {_next_run_str(task.next_run, task.status)}\n"
        )
    return result


def format_task_detail(tasks: dict[int, ScheduledTask], task_id: int):
    if task_id not in tasks:
        return "任务不存在。", None

    task = tasks[task_id]
    func_name = task.function.__name__
    to_send = task.args[0]
    messages = task.args[1]

    detail = f"任务ID: {task_id}\n"
    status = task.status.name
    detail += (
        f"{format_task_schedule(task)} | 状态: {status} | 执行次数: {_count_info(task.executions, task.count)} | "
        f"下次执行: {_next_run_str(task.next_run, status)}\n"
    )
    detail += "任务细节: \n"
    detail += f"函数名: {func_name} | 发送对象: {to_send} | 消息: \n"
    return detail, messages


def _next_run_str(next_run: float | None, status: str) -> str:
    return datetime.fromtimestamp(next_run).strftime("%Y-%m-%d %H:%M:%S") if next_run and status == "ACTIVE" else "暂无"


def format_task_schedule(task: ScheduledTask) -> str:
    if task.task_type == TaskType.INTERVAL:
        return f"每隔 {task.interval_seconds} 秒"
    if task.task_type == TaskType.DAILY:
        return f"每日 {task.daily_time}"
    return f"每周 星期{int(task.weekly_day or 0) + 1} {task.weekly_time}"


def _count_info(executions: int, count: int | None) -> str:
    return f"{executions}/{count if count else '∞'}"

