from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Protocol

from robot_core.observability import logger
from robot_core.foundation.types import Type
from robot_napcat.message import Message


log = logger.get_logger("message_service")
GROUP_MEMBER_NAME_CACHE_TTL_SECONDS = 10 * 60
GROUP_MEMBER_NAME_CACHE_MAX_SIZE = 10_000


@dataclass(slots=True)
class _GroupMemberNameCacheItem:
    name: str
    expires_at: float


class _GroupMemberNameCache:
    """群成员昵称专用缓存。

    热路径只执行普通字典查询；不维护 LRU 顺序，避免每条群消息都触发
    OrderedDict 移动和对象重建。相同昵称在有效期内不会重复写入。
    """

    def __init__(
        self,
        *,
        ttl_seconds: float = GROUP_MEMBER_NAME_CACHE_TTL_SECONDS,
        max_size: int = GROUP_MEMBER_NAME_CACHE_MAX_SIZE,
    ) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_size = max_size
        self._items: dict[tuple[str, str], _GroupMemberNameCacheItem] = {}
        self._lock = threading.Lock()

    def get(self, group_id: str, user_id: str) -> str | None:
        key = (group_id, user_id)
        now = time.monotonic()
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            if item.expires_at <= now:
                self._items.pop(key, None)
                return None
            return item.name

    def remember(self, group_id: str, user_id: str, name: str) -> None:
        key = (group_id, user_id)
        now = time.monotonic()
        with self._lock:
            item = self._items.get(key)
            if item is not None and item.name == name and item.expires_at > now:
                return
            if item is not None:
                item.name = name
                item.expires_at = now + self.ttl_seconds
                return
            if len(self._items) >= self.max_size:
                self._discard_one(now)
            self._items[key] = _GroupMemberNameCacheItem(
                name=name,
                expires_at=now + self.ttl_seconds,
            )

    def _discard_one(self, now: float) -> None:
        expired_key = next(
            (key for key, item in self._items.items() if item.expires_at <= now),
            None,
        )
        discard_key = expired_key if expired_key is not None else next(iter(self._items), None)
        if discard_key is not None:
            self._items.pop(discard_key, None)


class DisplayNameLookupPort(Protocol):
    """显示名查询依赖端口，由 NapCat Reply 适配器实现。"""

    def get_group_info(self, group_id: str) -> dict: ...

    def get_group_member_info(self, group_id: str, user_id: str) -> dict: ...

    def get_stranger_info(self, user_id: str) -> dict: ...


class MessageDisplayNameResolver:
    """消息显示名补齐服务。

    Bot 只负责调用该服务；服务通过 ReplyPort 查询群名、群成员名和陌生人昵称。
    群消息推送自带的群名片/昵称按“群号 + QQ号”缓存 10 分钟，后续 AT
    同一成员时优先复用缓存，未命中才查询 NapCat API。
    查询失败会降级为原始 ID，不影响事件处理链路。
    """

    def __init__(self, lookup: DisplayNameLookupPort) -> None:
        self.lookup = lookup
        self._group_member_names = _GroupMemberNameCache()

    def enrich(self, msg: Message) -> None:
        self._remember_group_message_sender(msg)
        needs_group_name = bool(msg.group_id and not msg.group_name)
        needs_notice_or_request_names = msg.post_type in {Type.Post.notice, Type.Post.request}
        lookup_ids = list(msg.mentioned_user_ids)
        if needs_notice_or_request_names:
            lookup_ids.extend([msg.user_id, msg.operator_id, msg.target_id])
        lookup_ids = self._display_lookup_ids(*lookup_ids)
        if not needs_group_name and not lookup_ids:
            return

        group_name = self._lookup_group_name(msg.group_id) if msg.group_id else None
        names: dict[str, str] = {}
        for user_id in lookup_ids:
            user_name = msg.known_display_name(user_id)
            if user_name and msg.group_id:
                self._group_member_names.remember(msg.group_id, user_id, user_name)
            elif msg.group_id:
                user_name = self._lookup_group_member_name(msg.group_id, user_id)
            if not user_name:
                user_name = self._lookup_stranger_name(user_id)
            if user_name:
                names[user_id] = user_name
        msg.set_display_names(group_name=group_name, names=names)

    @staticmethod
    def _display_lookup_ids(*values: str | None) -> list[str]:
        ids: list[str] = []
        for value in values:
            if not value:
                continue
            user_id = str(value)
            if user_id in {"0", "all", "unknown"} or user_id in ids:
                continue
            ids.append(user_id)
        return ids

    def _lookup_group_name(self, group_id: str | None) -> str | None:
        if not group_id or group_id == "0":
            return None
        try:
            data = self.lookup.get_group_info(group_id)
        except Exception as exc:
            log.debug("查询群名失败 group=%s error=%s", group_id, exc)
            return None
        group_name = data.get("group_name") or data.get("group_remark")
        if group_name and str(group_name) != str(group_id):
            return str(group_name)
        return None

    def _lookup_group_member_name(self, group_id: str, user_id: str) -> str | None:
        if not group_id or group_id == "0" or not user_id or user_id == "0":
            return None
        cached_name = self._group_member_names.get(group_id, user_id)
        if cached_name:
            return cached_name
        try:
            data = self.lookup.get_group_member_info(group_id, user_id)
        except Exception as exc:
            log.debug("查询群成员名失败 group=%s user=%s error=%s", group_id, user_id, exc)
            return None
        member_name = data.get("member_name") or data.get("card") or data.get("nickname")
        clean_name = self._clean_member_name(user_id, member_name)
        if clean_name:
            self._group_member_names.remember(group_id, user_id, clean_name)
            return clean_name
        return None

    def _remember_group_message_sender(self, msg: Message) -> None:
        if not (msg.is_message and msg.is_group and msg.group_id and msg.user_id):
            return
        member_name = self._clean_member_name(msg.user_id, msg.sender_name)
        if member_name:
            self._group_member_names.remember(msg.group_id, msg.user_id, member_name)

    @staticmethod
    def _clean_member_name(user_id: str, member_name: object) -> str | None:
        if member_name is None:
            return None
        clean_name = str(member_name).strip()
        if not clean_name or clean_name in {str(user_id), "unknown"}:
            return None
        return clean_name

    def _lookup_stranger_name(self, user_id: str) -> str | None:
        if not user_id or user_id == "0":
            return None
        try:
            data = self.lookup.get_stranger_info(user_id)
        except Exception as exc:
            log.debug("查询用户昵称失败 user=%s error=%s", user_id, exc)
            return None
        user_name = data.get("name") or data.get("nickname") or data.get("nick") or data.get("remark")
        if user_name and str(user_name) != str(user_id):
            return str(user_name)
        return None
