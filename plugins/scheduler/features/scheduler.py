from __future__ import annotations

from plugins.scheduler.features.controller import SchedulerController


def register(context, controller: SchedulerController) -> None:
    context.command(
        context.CmdType.text,
        controller.to_open,
        "#定时消息",
        context.Permission.owner,
        feature="scheduler",
        display_name="定时任务",
        description="定时消息任务管理。",
    )
