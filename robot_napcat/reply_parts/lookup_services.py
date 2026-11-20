from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from robot_core.foundation.types import Type
from robot_napcat.api.client import Api


GET_MSG_CACHE_TTL_SECONDS = 3600


class LookupCachePort(Protocol):
    def get(self, key: tuple[Any, ...]) -> Any | None: ...

    def set(self, key: tuple[Any, ...], value: Any, ttl: int | None = None) -> None: ...


class LookupClientPort(Protocol):
    cache: LookupCachePort

    def request(
        self,
        endpoint: str,
        payload: dict[str, Any] | None = None,
        *,
        method: str = "POST",
        timeout: int | float = 30,
    ) -> dict[str, Any]: ...

    def data_of(self, resp: dict[str, Any], default: Any = None) -> Any: ...


class GroupLookupService:
    """群资料、群成员和群消息历史查询服务。"""

    def __init__(self, client: LookupClientPort) -> None:
        self.client = client

    def get_group_info(self, group_id: str, no_cache: bool = False) -> dict[str, Any]:
        key = (Api.get_group_info, str(group_id))
        if not no_cache and (cached := self.client.cache.get(key)):
            return cached
        data = self.client.data_of(self.client.request(Api.get_group_info, {"group_id": str(group_id)}), {})
        info = {
            "group_id": str(data.get("group_id", group_id)),
            "group_name": data.get("group_remark") or data.get("group_name") or str(group_id),
            "group_mem_count": data.get("member_count", data.get("group_mem_count", 0)),
            "group_max_mem_count": data.get("max_member_count", data.get("group_max_mem_count", 0)),
            **({k: v for k, v in data.items() if k not in {"group_id", "group_remark", "group_name"}} if isinstance(data, dict) else {}),
        }
        self.client.cache.set(key, info)
        return info

    def get_group_member_info(self, group_id: str, user_id: str, no_cache: bool = False) -> dict[str, Any]:
        key = (Api.get_group_member_info, str(group_id), str(user_id))
        if not no_cache and (cached := self.client.cache.get(key)):
            return cached
        data = self.client.data_of(
            self.client.request(
                Api.get_group_member_info,
                {"group_id": str(group_id), "user_id": str(user_id), "no_cache": True},
            ),
            {},
        )
        info = {
            "group_id": str(data.get("group_id", group_id)),
            "user_id": str(data.get("user_id", user_id)),
            "member_name": data.get("card") or data.get("nickname") or data.get("member_name") or str(user_id),
            "sex": data.get("sex", "unknown"),
            "age": data.get("age", 0),
            "level": data.get("level", 0),
            "qq_level": data.get("qq_level", data.get("qqLevel", 0)),
            "role": data.get("role", Type.Role.member),
            "title": data.get("title", ""),
            "title_expire_time": data.get("title_expire_time", 0),
            "join_time": data.get("join_time", data.get("joinTime", 0)),
            "last_sent_time": data.get("last_sent_time", data.get("lastSpeakTime", 0)),
            "shut_up_timestamp": data.get("shut_up_timestamp", 0),
        }
        self.client.cache.set(key, info)
        return info

    def get_group_shut_list(self, group_id: str) -> list[dict[str, Any]]:
        return self.client.data_of(self.client.request(Api.get_group_shut_list, {"group_id": str(group_id)}), [])

    def get_group_msg_history(
        self,
        group_id: str,
        count: int,
        reverse_order: bool = True,
        *,
        message_seq: str | int = 0,
    ) -> dict[str, Any]:
        payload = {
            "group_id": str(group_id),
            "message_seq": str(message_seq),
            "count": int(count),
            "reverseOrder": bool(reverse_order),
        }
        key = (Api.get_group_msg_history, str(group_id), int(count), bool(reverse_order), str(message_seq))
        if cached := self.client.cache.get(key):
            if isinstance(cached, dict) and len(cached.get("messages", [])) >= count:
                return cached
        data = self.client.data_of(self.client.request(Api.get_group_msg_history, payload, timeout=600), {})
        self.client.cache.set(key, data, ttl=60)
        return data


class UserLookupService:
    """用户资料和好友列表查询服务。"""

    def __init__(self, client: LookupClientPort) -> None:
        self.client = client

    def get_stranger_info(self, user_id: str) -> dict[str, Any]:
        key = (Api.get_stranger_info, str(user_id))
        if cached := self.client.cache.get(key):
            return cached
        data = self.client.data_of(self.client.request(Api.get_stranger_info, {"user_id": str(user_id)}), {})
        info = {
            "user_id": str(data.get("user_id", user_id)),
            "name": data.get("remark") or data.get("nick") or data.get("nickname") or str(user_id),
            "regTime": data.get("regTime", data.get("reg_time", 0)),
            "sex": data.get("sex", "unknown"),
            "is_vip": data.get("is_vip", False),
            "is_years_vip": data.get("is_years_vip", False),
            "vip_level": data.get("vip_level", 0),
            "qid": data.get("qid", ""),
            "qqLevel": data.get("qqLevel", data.get("qq_level", 0)),
            "long_nick": data.get("long_nick", ""),
        }
        self.client.cache.set(key, info)
        return info

    def get_friend_list(self) -> list[dict[str, Any]]:
        return self.client.data_of(self.client.request(Api.get_friend_list, {"no_cache": False}, method="POST"), [])


class MessageLookupService:
    """消息查询服务。"""

    def __init__(self, client: LookupClientPort) -> None:
        self.client = client

    def get_msg(self, message_id: str) -> dict[str, Any]:
        key = (Api.get_msg, str(message_id))
        if cached := self.client.cache.get(key):
            return cached
        data = self.client.data_of(self.client.request(Api.get_msg, {"message_id": str(message_id)}), {})
        self.client.cache.set(key, data, ttl=GET_MSG_CACHE_TTL_SECONDS)
        return data

    def get_forward_msg(self, message_id: str) -> dict[str, Any]:
        return self.client.request(Api.get_forward_msg, {"message_id": str(message_id)})


@dataclass(slots=True)
class NapCatLookupServices:
    group: GroupLookupService
    user: UserLookupService
    message: MessageLookupService

    @classmethod
    def create(cls, client: LookupClientPort) -> NapCatLookupServices:
        return cls(
            group=GroupLookupService(client),
            user=UserLookupService(client),
            message=MessageLookupService(client),
        )
