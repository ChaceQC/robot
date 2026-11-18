from __future__ import annotations

from plugins.scheduler.features.controller import SchedulerController


scheduler_controller = SchedulerController()


def register(context):
    context.command(
        context.CmdType.text,
        scheduler_controller.to_open,
        "#定时消息",
        context.Permission.owner,
        feature="scheduler",
        display_name="定时任务",
        description="定时消息任务管理。",
    )
