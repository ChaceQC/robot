from __future__ import annotations

from plugins.core_permissions.services.base import PermissionFeatureBase
from robot_napcat.message import Message


class AdminManagementFeature(PermissionFeatureBase):
    feature_name = "admin_management"
    display_name = "管理员管理"
    description = "提供管理员列表、添加管理员和删除管理员命令。"

    def register(self) -> None:
        self.command("#管理员列表", self.show_admin, self.context.Permission.admin)
        self.command("#添加管理员", self.add_admin, self.context.Permission.owner)
        self.command("#删除管理员", self.del_admin, self.context.Permission.owner)

    def show_admin(self, msg: Message) -> None:
        admins = sorted(self.permissions.subjects("admin"))
        text = "管理员列表：\n" + ("\n".join(f"{i + 1}.{admin}" for i, admin in enumerate(admins)) if admins else "当前没有管理员")
        self.reply_text(msg, text)

    def add_admin(self, msg: Message) -> None:
        self.add_subject_command(msg, "admin", "管理员")

    def del_admin(self, msg: Message) -> None:
        self.del_subject_command(msg, "admin", "管理员")
