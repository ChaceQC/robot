from __future__ import annotations

from robot_core.foundation.types import Type
from robot_napcat.message_parts.event_context import BaseEventFormatter
from robot_napcat.message_parts.view import MessageView


class NoticeFormatter(BaseEventFormatter):
    def format(self, msg: MessageView) -> str:
        if msg.notice_type == Type.Notice.group_increase:
            body = self.join_body(
                f"操作人 {msg.operator_display_name}" if msg.operator_id else "",
                f"类型 {msg.sub_type}" if msg.sub_type else "",
            )
            return self.event_line(msg, "【系统通知】", "进群通知", body)
        if msg.notice_type == Type.Notice.group_decrease:
            body = self.join_body(
                f"操作人 {msg.operator_display_name}" if msg.operator_id else "",
                f"类型 {msg.sub_type}" if msg.sub_type else "",
            )
            return self.event_line(msg, "【系统通知】", "退群通知", body)
        if msg.notice_type == "group_upload":
            file_info = msg.file_info
            file_name = file_info.get("name") or file_info.get("file_name") or file_info.get("id")
            body = self.join_body(
                f"文件 {file_name}" if file_name else "",
                f"类型 {msg.sub_type}" if msg.sub_type else "",
            )
            return self.event_line(msg, "【系统通知】", "群文件上传", body)
        if msg.notice_type == Type.Notice.notify:
            return self._format_notify(msg)
        if msg.notice_type == Type.Notice.group_recall:
            body = self.join_body(
                f"操作人 {msg.operator_display_name}" if msg.operator_id else "",
                f"消息 {msg.message_id}" if msg.message_id else "",
                f"类型 {msg.sub_type}" if msg.sub_type else "",
            )
            return self.event_line(msg, "【系统通知】", "群撤回", body)
        if msg.notice_type == Type.Notice.friend_recall:
            return self.event_line(msg, "【系统通知】", "好友撤回", f"消息 {msg.message_id}" if msg.message_id else "")
        body = self.join_body(
            f"类型 {msg.notice_type}" if msg.notice_type else "",
            f"子类型 {msg.sub_type}" if msg.sub_type else "",
            f"目标 {msg.target_display_name}" if msg.target_id else "",
            f"操作人 {msg.operator_display_name}" if msg.operator_id else "",
            f"消息 {msg.message_id}" if msg.message_id else "",
        )
        return self.event_line(msg, "【系统通知】", "通知", body)

    def _format_notify(self, msg: MessageView) -> str:
        if msg.sub_type == Type.Notice.Notify.profile_like and msg.profile_like:
            actor = msg.user_display_name
            if msg.profile_like.operator_nick and msg.user_id:
                actor = f"{msg.profile_like.operator_nick}（{msg.user_id}）"
            return f"【系统通知】 【点赞状态】 好友 [{actor}]：点赞 {msg.profile_like.times} 次"
        if msg.sub_type == Type.Notice.Notify.poke:
            body = self.join_body(
                f"戳一戳 {msg.target_display_name}" if msg.target_id else "戳一戳",
                f"类型 {msg.sub_type}" if msg.sub_type else "",
            )
            return self.event_line(msg, "【系统通知】", "戳一戳状态", body)
        body = self.join_body(
            f"目标 {msg.target_display_name}" if msg.target_id else "",
            f"操作人 {msg.operator_display_name}" if msg.operator_id else "",
            f"类型 {msg.sub_type}" if msg.sub_type else "",
        )
        return self.event_line(msg, "【系统通知】", "状态通知", body)
