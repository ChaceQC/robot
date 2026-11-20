from __future__ import annotations

from plugins.core_permissions.services.base import PermissionFeatureBase
from robot_napcat.message import Message


class UserAccessListFeature(PermissionFeatureBase):
    feature_name = "user_access_lists"
    display_name = "用户黑白名单"
    description = "提供用户黑名单和用户白名单的增删查命令。"

    def register(self) -> None:
        self.command("#添加用户白名单", self.add_user_white, self.context.Permission.admin)
        self.command("#添加用户黑名单", self.add_user_black, self.context.Permission.admin)
        self.command("#删除用户黑名单", self.del_user_black, self.context.Permission.admin)
        self.command("#删除用户白名单", self.del_user_white, self.context.Permission.admin)
        self.command("#查看用户黑名单", self.show_user_black, self.context.Permission.admin)
        self.command("#查看用户白名单", self.show_user_white, self.context.Permission.admin)

    def add_user_black(self, msg: Message) -> None:
        target = self.extract_target_id(msg)
        if target in {self.permissions.owner_id, self.bot.self_id}:
            self.reply_text(msg, "不能添加主人或机器人！")
            return
        self.add_subject_command(msg, "black_user", "用户黑名单", target)

    def del_user_black(self, msg: Message) -> None:
        self.del_subject_command(msg, "black_user", "用户黑名单")

    def add_user_white(self, msg: Message) -> None:
        self.add_subject_command(msg, "white_user", "用户白名单")

    def del_user_white(self, msg: Message) -> None:
        self.del_subject_command(msg, "white_user", "用户白名单")

    def show_user_black(self, msg: Message) -> None:
        self.show_subjects(msg, "black_user", "用户黑名单")

    def show_user_white(self, msg: Message) -> None:
        self.show_subjects(msg, "white_user", "用户白名单")
