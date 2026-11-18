from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from robot_napcat.api.client import Api


class ActionCachePort(Protocol):
    def invalidate_prefix(self, *prefix: Any) -> None: ...


class ActionClientPort(Protocol):
    self_id: str
    cache: ActionCachePort

    def request(
        self,
        endpoint: str,
        payload: dict[str, Any] | None = None,
        *,
        method: str = "POST",
        timeout: int | float = 30,
    ) -> dict[str, Any]: ...


class BooleanActionCaller:
    """NapCat 动作类接口的 bool 调用器。"""

    def __init__(self, client: ActionClientPort) -> None:
        self.client = client

    def call(self, endpoint: str, payload: dict[str, Any], timeout: int | float = 30) -> bool:
        try:
            resp = self.client.request(endpoint, payload, timeout=timeout)
            return resp.get("status") in {"ok", "async"} or resp.get("retcode") == 0
        except Exception:
            return False


class ProfileActionService:
    """资料/社交动作服务。"""

    def __init__(self, caller: BooleanActionCaller) -> None:
        self.caller = caller

    def send_like(self, user_id: str, times: int = 1) -> bool:
        return self.caller.call(Api.send_like, {"user_id": str(user_id), "times": int(times)})


class GroupActionService:
    """群管理动作服务。"""

    def __init__(self, caller: BooleanActionCaller) -> None:
        self.caller = caller

    @property
    def client(self) -> ActionClientPort:
        return self.caller.client

    def set_group_special_title(self, group_id: str, user_id: str, special_title: str) -> bool:
        if len(special_title) > 6:
            return False
        return self.caller.call(
            Api.set_group_special_title,
            {"group_id": str(group_id), "user_id": str(user_id), "special_title": special_title},
        )

    def set_group_ban(self, group_id: str, user_id: str, duration: int = 5) -> bool:
        if str(user_id) == self.client.self_id:
            return False
        return self.caller.call(
            Api.set_group_ban,
            {"group_id": str(group_id), "user_id": str(user_id), "duration": int(duration) * 60},
        )

    def set_group_kick(self, group_id: str, user_id: str, reject_add_request: bool = False) -> bool:
        return self.caller.call(
            Api.set_group_kick,
            {
                "group_id": str(group_id),
                "user_id": str(user_id),
                "reject_add_request": bool(reject_add_request),
            },
        )

    def group_poke(self, group_id: str, user_id: str) -> bool:
        return self.caller.call(Api.group_poke, {"group_id": str(group_id), "user_id": str(user_id)})

    def set_group_admin(self, group_id: str, user_id: str, enable: bool = True) -> bool:
        return self.caller.call(
            Api.set_group_admin,
            {"group_id": str(group_id), "user_id": str(user_id), "enable": bool(enable)},
        )

    def set_group_card(self, group_id: str, user_id: str, card: str) -> bool:
        ok = self.caller.call(Api.set_group_card, {"group_id": str(group_id), "user_id": str(user_id), "card": card})
        if ok:
            self.client.cache.invalidate_prefix(Api.get_group_member_info, str(group_id), str(user_id))
        return ok


class MessageActionService:
    """消息动作服务。"""

    def __init__(self, caller: BooleanActionCaller) -> None:
        self.caller = caller

    def delete_msg(self, message_id: str) -> bool:
        return self.caller.call(Api.delete_msg, {"message_id": str(message_id)})

    def forward_group_single_msg(self, group_id: str, message_id: str) -> bool:
        return self.caller.call(Api.forward_group_single_msg, {"group_id": str(group_id), "message_id": str(message_id)})


class RequestActionService:
    """请求处理动作服务。"""

    def __init__(self, caller: BooleanActionCaller) -> None:
        self.caller = caller

    def set_group_add_request(self, flag: str, approve: bool = True, reason: str = "") -> bool:
        payload: dict[str, Any] = {"flag": flag, "approve": bool(approve)}
        if reason:
            payload["reason"] = reason
        return self.caller.call(Api.set_group_add_request, payload)


@dataclass(slots=True)
class NapCatActionServices:
    boolean: BooleanActionCaller
    profile: ProfileActionService
    group: GroupActionService
    message: MessageActionService
    request: RequestActionService

    @classmethod
    def create(cls, client: ActionClientPort) -> NapCatActionServices:
        boolean = BooleanActionCaller(client)
        return cls(
            boolean=boolean,
            profile=ProfileActionService(boolean),
            group=GroupActionService(boolean),
            message=MessageActionService(boolean),
            request=RequestActionService(boolean),
        )
