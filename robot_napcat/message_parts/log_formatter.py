from __future__ import annotations

from robot_core.foundation.types import Type
from robot_napcat.message_parts.notice_formatter import NoticeFormatter
from robot_napcat.message_parts.request_formatter import RequestFormatter
from robot_napcat.message_parts.segment_formatter import SegmentFormatter
from robot_napcat.message_parts.view import MessageView


class MessageLogFormatter:
    """Message 日志格式化门面。"""

    def __init__(
        self,
        *,
        segment_formatter: SegmentFormatter | None = None,
        notice_formatter: NoticeFormatter | None = None,
        request_formatter: RequestFormatter | None = None,
    ) -> None:
        self.segment_formatter = segment_formatter or SegmentFormatter()
        self.notice_formatter = notice_formatter or NoticeFormatter()
        self.request_formatter = request_formatter or RequestFormatter()

    def format(self, msg: MessageView, *, complete: bool = False) -> str:
        if msg.is_message:
            return self._format_chat_message(msg, complete=complete)
        if msg.post_type == Type.Post.notice:
            return self.notice_formatter.format(msg)
        if msg.post_type == Type.Post.request:
            return self.request_formatter.format(msg)
        if msg.post_type == Type.Post.meta_event:
            return "【心跳检测】 在线" if msg.online else "【心跳检测】 离线"
        return f"【未知事件】 {msg.raw_event}"

    def format_segments(self, msg: MessageView, *, complete: bool = False) -> str:
        return self.segment_formatter.format(msg, complete=complete)

    def _format_chat_message(self, msg: MessageView, *, complete: bool) -> str:
        prefix = "【接收消息】 " if msg.is_recv else "【发送消息】 "
        target = f"群 [{msg.group_display_name}] " if msg.is_group else "好友 "
        name = msg.user_display_name
        body = self.segment_formatter.format(msg, complete=complete)
        return f"{prefix}{target}[{name}]：{body}".strip()


DEFAULT_MESSAGE_LOG_FORMATTER = MessageLogFormatter()
