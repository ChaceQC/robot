from __future__ import annotations

from plugins.core_permissions.services.base import PermissionFeatureBase
from robot_napcat.message import Message


class GroupAccessListFeature(PermissionFeatureBase):
    feature_name = "group_access_lists"
    display_name = "群黑白名单"
    description = "提供群黑名单和群白名单的增删查命令。"

    def register(self) -> None:
        self.command("#添加群白名单", self.add_group_white, self.context.Permission.owner)
        self.command("#添加群黑名单", self.add_group_black, self.context.Permission.owner)
        self.command("#删除群黑名单", self.del_group_black, self.context.Permission.owner)
        self.command("#删除群白名单", self.del_group_white, self.context.Permission.owner)
        self.command("#查看群黑名单", self.show_group_black, self.context.Permission.admin)
        self.command("#查看群白名单", self.show_group_white, self.context.Permission.admin)

    def add_group_black(self, msg: Message) -> None:
        self.add_subject_command(msg, "black_group", "群黑名单")

    def del_group_black(self, msg: Message) -> None:
        self.del_subject_command(msg, "black_group", "群黑名单")

    def add_group_white(self, msg: Message) -> None:
        self.add_subject_command(msg, "white_group", "群白名单")

    def del_group_white(self, msg: Message) -> None:
        self.del_subject_command(msg, "white_group", "群白名单")

    def show_group_black(self, msg: Message) -> None:
        self.show_subjects(msg, "black_group", "群黑名单")

    def show_group_white(self, msg: Message) -> None:
        self.show_subjects(msg, "white_group", "群白名单")
