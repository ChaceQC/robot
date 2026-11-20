from __future__ import annotations

from typing import Any

from robot_napcat.message import Message


class PermissionFeatureBase:
    """权限管理插件功能基类。"""

    feature_name = "permission_base"
    display_name = "权限管理基础"
    description = "权限管理插件公共工具。"

    def __init__(self, context: Any) -> None:
        self.context = context
        self.bot = context.bot
        self.permissions = self.bot.permission_service

    def command(self, trigger: str, handler: Any, permission: str) -> None:
        self.context.command(
            self.context.CmdType.text,
            handler,
            trigger,
            permission,
            feature=self.feature_name,
            display_name=self.display_name,
            description=self.description,
        )

    def reply_text(self, msg: Message, text: str, *, at: bool | None = None) -> None:
        self.bot.reply_service.reply_text(msg, text, at=msg.is_group if at is None else at)

    @staticmethod
    def extract_target_id(msg: Message) -> str | None:
        for segment in msg.messages:
            if segment.get("type") == "at":
                qq = str(segment.get("data", {}).get("qq", ""))
                if qq.isdigit():
                    return qq
        if msg.messages and msg.messages[0].get("type") == "text":
            parts = str(msg.messages[0].get("data", {}).get("text", "")).strip().split()
            if len(parts) >= 2 and parts[1].isdigit():
                return parts[1]
        return None

    def add_subject_command(self, msg: Message, kind: str, label: str, target: str | None = None) -> None:
        subject_id = target or self.extract_target_id(msg)
        if not subject_id:
            self.reply_text(msg, "请输入正确的 QQ 号或群号！")
            return
        if subject_id in self.permissions.subjects(kind):
            self.reply_text(msg, f"该对象已经在{label}中！")
            return
        self.permissions.add_subject(kind, subject_id)
        self.reply_text(msg, "添加成功！")

    def del_subject_command(self, msg: Message, kind: str, label: str) -> None:
        subject_id = self.extract_target_id(msg)
        if not subject_id:
            self.reply_text(msg, "请输入正确的 QQ 号或群号！")
            return
        if subject_id not in self.permissions.subjects(kind):
            self.reply_text(msg, f"该对象不在{label}中！")
            return
        self.permissions.remove_subject(kind, subject_id)
        self.reply_text(msg, "删除成功！")

    def show_subjects(self, msg: Message, kind: str, label: str) -> None:
        values = sorted(self.permissions.subjects(kind))
        text = f"{label}列表：\n" + ("\n".join(f"{i + 1}.{value}" for i, value in enumerate(values)) if values else f"当前没有{label}！")
        self.reply_text(msg, text)
