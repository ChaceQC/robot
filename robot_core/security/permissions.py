from __future__ import annotations

from robot_core.configuration.config import Config
from robot_core.foundation.exceptions import CaptExceptions, ErrorType
from robot_core.security.policies import AccessListPolicy, RolePermissionPolicy
from robot_core.persistence.storage import SQLiteStorage, get_storage
from robot_napcat.message import Message


class Permission:
    owner = "owner"
    admin = "admin"
    users = "users"


class PermissionService:
    """权限策略服务。

    负责 owner/admin/users、黑名单、白名单和权限主体维护。
    不负责命令匹配，也不负责执行 handler。
    """

    Permission = Permission

    def __init__(self, storage: SQLiteStorage | None = None, config: Config | None = None) -> None:
        self.config = config or Config()
        self.storage = storage or get_storage()
        self.role_policy = RolePermissionPolicy(self.storage, self.config)
        self.access_policy = AccessListPolicy(self.storage, self.config)
        self.storage.preload_permissions()

    @property
    def owner_id(self) -> str:
        return self.config.owner_id

    @property
    def using_black(self) -> bool:
        return self.config.using_black

    @property
    def using_white(self) -> bool:
        return self.config.using_white

    def set_using_black(self, using_black: bool) -> None:
        self.config.set_using_black(using_black)

    def set_using_white(self, using_white: bool) -> None:
        self.config.set_using_white(using_white)

    def has_permission(self, permission: str, user_id: str | None) -> bool:
        try:
            return self.role_policy.has_permission(permission, user_id)
        except ValueError as exc:
            raise CaptExceptions(ErrorType.Args_Error, str(exc)) from exc

    def can_execute(self, msg: Message) -> bool:
        return self.access_policy.decide(msg).allowed

    def add_subject(self, kind: str, subject_id: str) -> None:
        self.storage.add_permission(kind, subject_id)

    def remove_subject(self, kind: str, subject_id: str) -> None:
        self.storage.remove_permission(kind, subject_id)

    def subjects(self, kind: str) -> set[str]:
        return self.storage.permissions(kind)
