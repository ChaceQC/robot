from __future__ import annotations

from datetime import datetime

from plugins.scheduler.services.task_models import ScheduledTask, TaskType


def format_task_list(tasks: dict[int, ScheduledTask]) -> str:
    if not tasks or len(tasks) == 1:
        return "没有定时任务。\n"

    result = "定时任务列表:\n"
    for task_id, task in tasks.items():
        if task_id == 0:
            continue
        result += (
            f"ID: {task_id} | {_type_info(task)} | 状态: {task.status.name} | "
            f"执行次数: {_count_info(task)} | 下次执行: {_next_run_str(task)}\n"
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
    detail += f"{_type_info(task)} | 状态: {task.status.name} | 执行次数: {_count_info(task)} | 下次执行: {_next_run_str(task)}\n"
    detail += "任务细节: \n"
    detail += f"函数名: {func_name} | 发送对象: {to_send} | 消息: \n"
    return detail, messages


def _next_run_str(task: ScheduledTask) -> str:
    return datetime.fromtimestamp(task.next_run).strftime("%Y-%m-%d %H:%M:%S") if task.next_run and task.status.name == "ACTIVE" else "暂无"


def _type_info(task: ScheduledTask) -> str:
    if task.task_type == TaskType.INTERVAL:
        return f"每隔 {task.interval_seconds} 秒"
    if task.task_type == TaskType.DAILY:
        return f"每日 {task.daily_time}"
    return f"每周 星期{int(task.weekly_day or 0) + 1} {task.weekly_time}"


def _count_info(task: ScheduledTask) -> str:
    return f"{task.executions}/{task.count if task.count else '∞'}"

