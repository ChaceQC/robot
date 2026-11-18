from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Protocol

from robot_core.commands.models import CommandEntry
from robot_core.commands.router import CommandRouter
from robot_core.commands.services import CommandExecutionService, MessageStatsRecorder
from robot_core.observability import logger
from robot_core.observability.logger.events import LogEvent
from robot_core.observability.timing import SLOW_COMMAND_THRESHOLD_SECONDS, format_duration
from robot_napcat.message import Message


@dataclass(slots=True)
class CommandPipelineContext:
    msg: Message
    matched_entries: list[CommandEntry] = field(default_factory=list)


class CommandPipelineStep(Protocol):
    def handle(self, context: CommandPipelineContext) -> None:
        ...


class MessageStatsStep:
    """命令管线步骤：记录群消息统计。"""

    def __init__(self, recorder: MessageStatsRecorder) -> None:
        self.recorder = recorder

    def handle(self, context: CommandPipelineContext) -> None:
        self.recorder.record(context.msg)


class CommandMatchStep:
    """命令管线步骤：匹配命令。"""

    def __init__(self, router: CommandRouter) -> None:
        self.router = router

    def handle(self, context: CommandPipelineContext) -> None:
        context.matched_entries = self.router.match(context.msg)


class CommandHandlerExecutionStep:
    """命令管线步骤：执行匹配 handler。"""

    def __init__(self, executor: CommandExecutionService) -> None:
        self.executor = executor

    def handle(self, context: CommandPipelineContext) -> None:
        self.executor.execute(context.matched_entries, context.msg)


class CommandPipeline:
    """命令执行管线。"""

    def __init__(self, steps: list[CommandPipelineStep]) -> None:
        self.steps = steps

    def execute(self, msg: Message) -> CommandPipelineContext:
        context = CommandPipelineContext(msg=msg)
        timings: dict[str, float] = {}
        started = time.perf_counter()
        for step in self.steps:
            step_started = time.perf_counter()
            try:
                step.handle(context)
            finally:
                timings[step.__class__.__name__] = time.perf_counter() - step_started
        total = time.perf_counter() - started
        if total <= SLOW_COMMAND_THRESHOLD_SECONDS:
            return context
        text = (
            "命令处理分段 "
            f"stats={format_duration(timings.get('MessageStatsStep', 0.0))} "
            f"match={format_duration(timings.get('CommandMatchStep', 0.0))} "
            f"handlers={format_duration(timings.get('CommandHandlerExecutionStep', 0.0))} "
            f"total={format_duration(total)}"
        )
        logger.log_bus.publish(
            LogEvent(
                channel="system",
                level="DEBUG",
                message=text,
                created=time.time(),
                logger_name="robot.bot",
            )
        )
        logger.enqueue_file_log(
            "robot.bot",
            logging.DEBUG,
            "%s",
            (text,),
            pathname=__file__,
        )
        return context
