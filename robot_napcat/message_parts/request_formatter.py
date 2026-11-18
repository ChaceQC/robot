from __future__ import annotations

from robot_core.foundation.types import Type
from robot_napcat.message_parts.event_context import BaseEventFormatter
from robot_napcat.message_parts.view import MessageView


class RequestFormatter(BaseEventFormatter):
    def format(self, msg: MessageView) -> str:
        if msg.request_type == Type.Request.friend:
            return self.event_line(msg, "【请求消息】", "好友申请", msg.comment or "")
        if msg.request_type == Type.Request.group:
            body = self.join_body(msg.comment or "", f"类型 {msg.sub_type}" if msg.sub_type else "")
            return self.event_line(msg, "【请求消息】", "加群申请", body)
        body = self.join_body(f"类型 {msg.request_type}" if msg.request_type else "", msg.comment or "")
        return self.event_line(msg, "【请求消息】", "请求", body)
