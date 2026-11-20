from __future__ import annotations

import time
from typing import Protocol

from robot_core.events.display_names import MessageDisplayNameResolver
from robot_core.events.replies import MessageReplyResolver
from robot_core.events.services import MessageEventGuard, MessageEventReporter
from robot_core.observability import logger as robot_logger
from robot_napcat.message import Message


class EventParser(Protocol):
    def parse(self, raw_json: str) -> Message:
        ...


class CommandExecutor(Protocol):
    def execute(self, msg: Message) -> object:
        ...


class MessageEventPipeline:
    """消息事件处理管线。

    职责：
    - 通过适配器将原始事件构造成 Message。
    - 显示名补齐。
    - message 日志记录。
    - command 执行分发。

    不负责 WebSocket 连接、发送队列和插件生命周期。
    """

    def __init__(
        self,
        *,
        parser: EventParser,
        display_names: MessageDisplayNameResolver,
        command_executor: CommandExecutor,
        guard: MessageEventGuard | None = None,
        reporter: MessageEventReporter | None = None,
        reply_resolver: MessageReplyResolver | None = None,
    ) -> None:
        self.display_names = display_names
        self.command_executor = command_executor
        self.parser = parser
        self.guard = guard or MessageEventGuard()
        self.reporter = reporter or MessageEventReporter()
        self.reply_resolver = reply_resolver

    def process(self, raw_json: str, submitted_at: float | None = None) -> str:
        with robot_logger.log_bus.batch():
            return self._process(raw_json, submitted_at)

    def _process(self, raw_json: str, submitted_at: float | None) -> str:
        started = time.perf_counter()
        stage_started = started
        stages = {
            "queue": started - submitted_at if submitted_at is not None else 0.0,
            "raw": 0.0,
            "parse": 0.0,
            "reply": 0.0,
            "names": 0.0,
            "guard": 0.0,
            "report": 0.0,
            "command": 0.0,
        }

        def finish_stage(name: str) -> None:
            nonlocal stage_started
            now = time.perf_counter()
            stages[name] += now - stage_started
            stage_started = now

        try:
            self.reporter.report_raw(raw_json)
            finish_stage("raw")
            msg = self.parser.parse(raw_json)
            finish_stage("parse")
            if self.reply_resolver is not None:
                self.reply_resolver.remember(msg)
            finish_stage("reply")
            self.display_names.enrich(msg)
            finish_stage("names")
            decision = self.guard.decide(msg)
            finish_stage("guard")
            if not decision.accepted:
                self.reporter.report_rejected(msg, decision)
                finish_stage("report")
                return decision.reason
            self.reporter.report_message(msg)
            finish_stage("report")
            self.command_executor.execute(msg)
            finish_stage("command")
            return "accepted"
        except Exception as exc:
            self.reporter.report_failure(exc, raw_json)
            return "failed"
        finally:
            processing = time.perf_counter() - started
            self.reporter.report_stage_durations(stages, stages["queue"] + processing)
            self.reporter.report_duration(processing)
