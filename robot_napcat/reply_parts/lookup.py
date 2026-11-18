from __future__ import annotations

from typing import Any

from robot_napcat.reply_parts.lookup_services import NapCatLookupServices


class NapCatLookupMixin:
    """NapCat 查询类接口。"""

    @property
    def lookup_services(self) -> NapCatLookupServices:
        services = getattr(self, "_lookup_services", None)
        if services is None:
            services = NapCatLookupServices.create(self)
            setattr(self, "_lookup_services", services)
        return services

    def get_group_info(self, group_id: str, no_cache: bool = False) -> dict[str, Any]:
        return self.lookup_services.group.get_group_info(group_id, no_cache)

    def get_msg(self, message_id: str) -> dict[str, Any]:
        return self.lookup_services.message.get_msg(message_id)

    def get_group_member_info(self, group_id: str, user_id: str, no_cache: bool = False) -> dict[str, Any]:
        return self.lookup_services.group.get_group_member_info(group_id, user_id, no_cache)

    def get_stranger_info(self, user_id: str) -> dict[str, Any]:
        return self.lookup_services.user.get_stranger_info(user_id)

    def get_friend_list(self) -> list[dict[str, Any]]:
        return self.lookup_services.user.get_friend_list()

    def get_group_shut_list(self, group_id: str) -> list[dict[str, Any]]:
        return self.lookup_services.group.get_group_shut_list(group_id)

    def get_forward_msg(self, message_id: str) -> dict[str, Any]:
        return self.lookup_services.message.get_forward_msg(message_id)

    def get_group_msg_history(
        self,
        group_id: str,
        count: int,
        reverse_order: bool = True,
        *,
        message_seq: str | int = 0,
    ) -> dict[str, Any]:
        return self.lookup_services.group.get_group_msg_history(
            group_id,
            count,
            reverse_order,
            message_seq=message_seq,
        )
