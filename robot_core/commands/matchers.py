from __future__ import annotations

from typing import Protocol

from robot_core.commands.models import CommandEntry, CmdType
from robot_core.events.model import Event
from robot_core.foundation.types import Type
from robot_napcat.message import Message


class CommandMatcher(Protocol):
    def supports(self, entry: CommandEntry, msg: Message) -> bool:
        ...

    def matches(self, entry: CommandEntry, msg: Message) -> bool:
        ...


class TextCommandMatcher:
    """文本前缀命令匹配策略。"""

    def supports(self, entry: CommandEntry, msg: Event) -> bool:
        return msg.is_message and entry.cmd_type == CmdType.text

    def matches(self, entry: CommandEntry, msg: Event) -> bool:
        if not isinstance(entry.trigger, str):
            return False
        for segment in msg.messages:
            if segment.get("type") != Type.Msg.text:
                continue
            text = str(segment.get("data", {}).get("text", "")).lstrip()
            if text.startswith(entry.trigger):
                return True
        return False


class RegexCommandMatcher:
    """正则/函数命令匹配策略。"""

    def supports(self, entry: CommandEntry, msg: Event) -> bool:
        return msg.is_message and entry.cmd_type == CmdType.re

    def matches(self, entry: CommandEntry, msg: Event) -> bool:
        return callable(entry.trigger) and bool(entry.trigger(msg.raw_message or ""))


class MessageCommandMatcher:
    """将完整结构化消息交给谓词，不重新拼接 CQ 字符串。"""

    def supports(self, entry: CommandEntry, msg: Event) -> bool:
        return msg.is_message and entry.cmd_type == CmdType.message

    def matches(self, entry: CommandEntry, msg: Message) -> bool:
        return callable(entry.trigger) and bool(entry.trigger(msg))


class AtCommandMatcher:
    """at bot 命令匹配策略。"""

    def supports(self, entry: CommandEntry, msg: Event) -> bool:
        return msg.is_message and entry.cmd_type == CmdType.at

    def matches(self, entry: CommandEntry, msg: Event) -> bool:
        return any(
            segment.get("type") == Type.Msg.at and str(segment.get("data", {}).get("qq")) == msg.self_id
            for segment in msg.messages
        )


class EventCommandMatcher:
    """notice/request/meta 子类型命令匹配策略。"""

    def supports(self, entry: CommandEntry, msg: Event) -> bool:
        return not msg.is_message

    def matches(self, entry: CommandEntry, msg: Event) -> bool:
        return entry.cmd_type in {msg.notice_type, msg.sub_type, msg.request_type}


class CommandMatcherRegistry:
    """命令 matcher 策略注册表。"""

    def __init__(self, matchers: list[CommandMatcher] | None = None) -> None:
        self.matchers = matchers or [
            TextCommandMatcher(),
            RegexCommandMatcher(),
            MessageCommandMatcher(),
            AtCommandMatcher(),
            EventCommandMatcher(),
        ]

    def matches(self, entry: CommandEntry, msg: Message) -> bool:
        return any(matcher.supports(entry, msg) and matcher.matches(entry, msg) for matcher in self.matchers)
