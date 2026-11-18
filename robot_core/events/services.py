from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

import msgspec

from robot_core.observability import logger
from robot_core.observability.logger.events import LogEvent
from robot_core.observability.timing import SLOW_MESSAGE_THRESHOLD_SECONDS, format_duration
from robot_napcat.message import Message
from robot_napcat.message.payload import NapCatEventPayload


bot_log = logger.get_logger("bot")
message_log = logger.get_logger("message")


class RawEventParser:
    """NapCat raw event 解析服务。"""

    def __init__(self) -> None:
        self.decoder = msgspec.json.Decoder(type=NapCatEventPayload)

    def parse(self, raw_json: str) -> Message:
        try:
            event = self.decoder.decode(raw_json)
        except msgspec.DecodeError as exc:
            raise ValueError(f"NapCat event JSON 解析失败: {exc}") from exc
        return Message.from_payload(event, raw_json)


@dataclass(frozen=True, slots=True)
class EventGuardDecision:
    accepted: bool
    reason: str = ""

    @classmethod
    def accept(cls) -> EventGuardDecision:
        return cls(True, "")

    @classmethod
    def reject(cls, reason: str) -> EventGuardDecision:
        return cls(False, reason)


class MessageEventGuard:
    """事件处理守卫。"""

    def decide(self, msg: Message) -> EventGuardDecision:
        if not msg.is_message and not msg.online:
            return EventGuardDecision.reject("offline")
        return EventGuardDecision.accept()


class MessageEventReporter:
    """事件处理日志报告服务。"""

    def report_raw(self, raw_json: str) -> None:
        logger.log_bus.publish(
            LogEvent(
                channel="message",
                level="DEBUG",
                message=raw_json,
                created=time.time(),
                logger_name="robot.message",
                raw_event=True,
            )
        )
        logger.enqueue_file_log(
            "robot.message",
            logging.DEBUG,
            "raw event: %s",
            (raw_json,),
            pathname=__file__,
        )

    def report_message(self, msg: Message) -> None:
        text = msg.formated_all()
        logger.log_bus.publish(
            LogEvent(
                channel="message",
                level="INFO",
                message=text,
                created=time.time(),
                logger_name="robot.message",
            )
        )
        logger.enqueue_file_log(
            "robot.message",
            logging.INFO,
            "%s",
            (text,),
            pathname=__file__,
        )

    def report_rejected(self, msg: Message, decision: EventGuardDecision) -> None:
        if decision.reason == "offline":
            message_log.error("【连接告警】收到 QQ 离线事件 self_id=%s", msg.self_id)
            bot_log.warning("收到离线事件 self_id=%s", msg.self_id)
            return
        bot_log.warning("事件被跳过 reason=%s self_id=%s", decision.reason, msg.self_id)

    def report_failure(self, exc: Exception, raw_json: str) -> None:
        bot_log.exception("消息处理失败 error=%s raw=%s", exc, raw_json[:500])

    def report_stage_durations(self, stages: dict[str, float], total: float) -> None:
        if total <= SLOW_MESSAGE_THRESHOLD_SECONDS:
            return
        bot_log.debug(
            "消息处理分段 raw=%s parse=%s reply=%s names=%s guard=%s report=%s command=%s total=%s",
            format_duration(stages.get("raw", 0.0)),
            format_duration(stages.get("parse", 0.0)),
            format_duration(stages.get("reply", 0.0)),
            format_duration(stages.get("names", 0.0)),
            format_duration(stages.get("guard", 0.0)),
            format_duration(stages.get("report", 0.0)),
            format_duration(stages.get("command", 0.0)),
            format_duration(total),
        )

    def report_duration(self, seconds: float) -> None:
        bot_log.debug("消息处理耗时 %s", format_duration(seconds))
