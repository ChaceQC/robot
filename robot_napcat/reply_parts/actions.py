from __future__ import annotations

from typing import Any

from robot_napcat.reply_parts.action_services import NapCatActionServices


class NapCatActionMixin:
    """NapCat 动作类接口：点赞、群管理、撤回、请求处理等。"""

    @property
    def action_services(self) -> NapCatActionServices:
        services = getattr(self, "_action_services", None)
        if services is None:
            services = NapCatActionServices.create(self)
            setattr(self, "_action_services", services)
        return services

    def send_like(self, user_id: str, times: int = 1) -> bool:
        return self.action_services.profile.send_like(user_id, times)

    def set_group_special_title(self, group_id: str, user_id: str, special_title: str) -> bool:
        return self.action_services.group.set_group_special_title(group_id, user_id, special_title)

    def set_group_ban(self, group_id: str, user_id: str, duration: int = 5) -> bool:
        return self.action_services.group.set_group_ban(group_id, user_id, duration)

    def set_group_kick(self, group_id: str, user_id: str, reject_add_request: bool = False) -> bool:
        return self.action_services.group.set_group_kick(group_id, user_id, reject_add_request)

    def group_poke(self, group_id: str, user_id: str) -> bool:
        return self.action_services.group.group_poke(group_id, user_id)

    def set_group_admin(self, group_id: str, user_id: str, enable: bool = True) -> bool:
        return self.action_services.group.set_group_admin(group_id, user_id, enable)

    def set_group_card(self, group_id: str, user_id: str, card: str) -> bool:
        return self.action_services.group.set_group_card(group_id, user_id, card)

    def delete_msg(self, message_id: str) -> bool:
        return self.action_services.message.delete_msg(message_id)

    def forward_group_single_msg(self, group_id: str, message_id: str) -> bool:
        return self.action_services.message.forward_group_single_msg(group_id, message_id)

    def set_group_add_request(self, flag: str, approve: bool = True, reason: str = "") -> bool:
        return self.action_services.request.set_group_add_request(flag, approve, reason)

    def _bool(self, endpoint: str, payload: dict[str, Any], timeout: int | float = 30) -> bool:
        return self.action_services.boolean.call(endpoint, payload, timeout)
