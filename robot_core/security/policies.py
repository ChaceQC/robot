from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from robot_napcat.message import Message


class PermissionConfigPort(Protocol):
    owner_id: str
    using_black: bool
    using_white: bool


class PermissionStoragePort(Protocol):
    def permissions(self, kind: str) -> set[str]:
        ...


@dataclass(frozen=True, slots=True)
class PermissionDecision:
    allowed: bool
    reason: str = ""
    user_id: str = ""
    group_id: str = ""

    @classmethod
    def allow(cls, *, user_id: str = "", group_id: str = "") -> PermissionDecision:
        return cls(True, "", user_id, group_id)

    @classmethod
    def deny(cls, reason: str, *, user_id: str = "", group_id: str = "") -> PermissionDecision:
        return cls(False, reason, user_id, group_id)


class RolePermissionPolicy:
    """owner/admin/users 命令权限策略。"""

    def __init__(self, storage: PermissionStoragePort, config: PermissionConfigPort) -> None:
        self.storage = storage
        self.config = config

    def has_permission(self, permission: str, user_id: str | None) -> bool:
        user_id = str(user_id or "")
        if permission == "owner":
            return user_id == self.config.owner_id
        if permission == "admin":
            return user_id == self.config.owner_id or user_id in self.storage.permissions("admin")
        if permission == "users":
            return True
        raise ValueError(f"未知权限: {permission}")


class AccessListPolicy:
    """黑白名单访问控制策略。"""

    def __init__(self, storage: PermissionStoragePort, config: PermissionConfigPort) -> None:
        self.storage = storage
        self.config = config

    def decide(self, msg: Message) -> PermissionDecision:
        user_id = str(msg.user_id or "")
        group_id = str(msg.group_id or "")

        if user_id and user_id == self.config.owner_id:
            return PermissionDecision.allow(user_id=user_id, group_id=group_id)

        if user_id and user_id in self.storage.permissions("black_user"):
            return PermissionDecision.deny("black_user", user_id=user_id, group_id=group_id)

        if group_id and self.config.using_black and group_id in self.storage.permissions("black_group"):
            return PermissionDecision.deny("black_group", user_id=user_id, group_id=group_id)

        if self.config.using_white:
            white_groups = self.storage.permissions("white_group")
            white_users = self.storage.permissions("white_user")
            if group_id and group_id not in white_groups and user_id not in white_users:
                return PermissionDecision.deny("white_group", user_id=user_id, group_id=group_id)
            if not group_id and user_id and user_id not in white_users and user_id != self.config.owner_id:
                return PermissionDecision.deny("white_user", user_id=user_id, group_id=group_id)

        return PermissionDecision.allow(user_id=user_id, group_id=group_id)
