from __future__ import annotations

import time
from typing import Protocol

from robot_core.events.services import MessageEventGuard, MessageEventReporter, RawEventParser
from robot_core.events.display_names import MessageDisplayNameResolver
from robot_core.events.replies import MessageReplyResolver
from robot_core.observability import logger as robot_logger
from robot_napcat.message import Message


class CommandExecutor(Protocol):
    def execute(self, msg: Message) -> None:
        ...


class MessageEventPipeline:
    """NapCat 事件处理管线。

    职责：
    - raw JSON 解析。
    - Message 模型构造。
    - 显示名补齐。
    - message 日志记录。
    - command 执行分发。

    不负责 WebSocket 连接、发送队列和插件生命周期。
    """

    def __init__(
        self,
        *,
        display_names: MessageDisplayNameResolver,
        command_executor: CommandExecutor,
        parser: RawEventParser | None = None,
        guard: MessageEventGuard | None = None,
        reporter: MessageEventReporter | None = None,
        reply_resolver: MessageReplyResolver | None = None,
    ) -> None:
        self.display_names = display_names
        self.command_executor = command_executor
        self.parser = parser or RawEventParser()
        self.guard = guard or MessageEventGuard()
        self.reporter = reporter or MessageEventReporter()
        self.reply_resolver = reply_resolver

    def process(self, raw_json: str) -> str:
        with robot_logger.log_bus.batch():
            return self._process(raw_json)

    def _process(self, raw_json: str) -> str:
        started = time.perf_counter()
        stage_started = started
        stages = {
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
                self.reply_resolver.enrich(msg)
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
            total = time.perf_counter() - started
            self.reporter.report_stage_durations(stages, total)
            self.reporter.report_duration(total)
