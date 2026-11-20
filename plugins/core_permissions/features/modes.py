from __future__ import annotations

from plugins.core_permissions.services.base import PermissionFeatureBase
from robot_napcat.message import Message


class AccessModeFeature(PermissionFeatureBase):
    feature_name = "access_modes"
    display_name = "黑白名单模式"
    description = "提供开启/关闭黑名单和白名单模式命令。"

    def register(self) -> None:
        self.command("#开启黑名单", self.using_black, self.context.Permission.owner)
        self.command("#开启白名单", self.using_white, self.context.Permission.owner)
        self.command("#关闭黑名单", self.not_using_black, self.context.Permission.owner)
        self.command("#关闭白名单", self.not_using_white, self.context.Permission.owner)

    def set_mode(self, msg: Message, *, black: bool | None = None, white: bool | None = None) -> None:
        if black is not None:
            self.permissions.set_using_black(black)
        if white is not None:
            self.permissions.set_using_white(white)
        self.reply_text(msg, "操作成功！")

    def using_black(self, msg: Message) -> None:
        self.set_mode(msg, black=True)

    def not_using_black(self, msg: Message) -> None:
        self.set_mode(msg, black=False)

    def using_white(self, msg: Message) -> None:
        self.set_mode(msg, white=True)

    def not_using_white(self, msg: Message) -> None:
        self.set_mode(msg, white=False)
