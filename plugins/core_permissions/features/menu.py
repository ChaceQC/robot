from __future__ import annotations

from plugins.core_permissions.services.base import PermissionFeatureBase
from robot_napcat.message import Message


class PermissionMenuFeature(PermissionFeatureBase):
    feature_name = "permission_menu"
    display_name = "权限功能菜单"
    description = "提供 #功能菜单，展示当前已注册命令。"

    def register(self) -> None:
        self.command("#功能菜单", self.show_menu, self.context.Permission.users)

    def show_menu(self, msg: Message) -> None:
        lines = ["功能菜单："]
        for i, entry in enumerate(self.bot.command_router.entries, 1):
            trigger = entry.trigger.__name__ if callable(entry.trigger) else entry.trigger or entry.cmd_type
            lines.append(f"{i}. [{entry.plugin}/{entry.feature}] {trigger} ({entry.permission})")
        self.reply_text(msg, "\n".join(lines))
