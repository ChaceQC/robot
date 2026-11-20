from __future__ import annotations

import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

import requests

from robot_core.configuration.config import Config
from robot_core.foundation.exceptions import CaptExceptions, ErrorType
from robot_napcat.api.transport import (
    NapCatApiTransport,
    NapCatApiTransportError,
    NapCatApiTransportUnavailable,
)


class Api:
    """NapCat API 端点。

    端点与参数以 NapCat WebUI `debug/http` 页面为准。
    """

    set_qq_profile = "/set_qq_profile"
    ArkSharePeer = "/ArkSharePeer"
    ArkShareGroup = "/ArkShareGroup"
    set_online_status = "/set_online_status"
    get_friends_with_category = "/get_friends_with_category"
    set_qq_avatar = "/set_qq_avatar"
    send_like = "/send_like"
    set_friend_add_request = "/set_friend_add_request"
    get_friend_list = "/get_friend_list"
    get_profile_like = "/get_profile_like"
    send_private_msg = "/send_private_msg"
    send_private_forward_msg = "/send_private_forward_msg"
    send_group_msg = "/send_group_msg"
    group_poke = "/group_poke"
    send_group_forward_msg = "/send_group_forward_msg"
    delete_msg = "/delete_msg"
    get_group_member_info = "/get_group_member_info"
    get_group_list = "/get_group_list"
    send_group_sign = "/send_group_sign"
    get_ai_characters = "/get_ai_characters"
    send_group_ai_record = "/send_group_ai_record"
    get_group_shut_list = "/get_group_shut_list"
    get_group_info = "/get_group_info"
    get_msg = "/get_msg"
    get_stranger_info = "/get_stranger_info"
    set_group_special_title = "/set_group_special_title"
    set_group_ban = "/set_group_ban"
    set_group_kick = "/set_group_kick"
    set_group_admin = "/set_group_admin"
    set_group_card = "/set_group_card"
    forward_group_single_msg = "/forward_group_single_msg"
    get_forward_msg = "/get_forward_msg"
    set_group_add_request = "/set_group_add_request"
    get_group_msg_history = "/get_group_msg_history"
    send_forward_msg = "/send_forward_msg"


@dataclass(slots=True)
class CacheItem:
    value: Any
    expires_at: float


class SimpleCache:
    """线程安全 TTL 缓存。只缓存 NapCat 查询类接口，不缓存业务数据。"""

    def __init__(self, ttl: int = 300, max_size: int = 1000) -> None:
        self.ttl = ttl
        self.max_size = max_size
        self._items: OrderedDict[tuple[Any, ...], CacheItem] = OrderedDict()
        self._lock = threading.RLock()

    def get(self, key: tuple[Any, ...]) -> Any | None:
        now = time.time()
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            if item.expires_at < now:
                self._items.pop(key, None)
                return None
            self._items.move_to_end(key)
            return item.value

    def set(self, key: tuple[Any, ...], value: Any, ttl: int | None = None) -> None:
        with self._lock:
            expires_in = self.ttl if ttl is None else ttl
            self._items[key] = CacheItem(value=value, expires_at=time.time() + expires_in)
            self._items.move_to_end(key)
            while len(self._items) > self.max_size:
                self._items.popitem(last=False)

    def invalidate_prefix(self, *prefix: Any) -> None:
        with self._lock:
            keys = [key for key in self._items if key[: len(prefix)] == prefix]
            for key in keys:
                self._items.pop(key, None)


class NapCatClient:
    def __init__(self, config: Config | None = None) -> None:
        self.config = config if config is not None else Config()
        self.session = requests.Session()
        self.cache = SimpleCache()
        self._api_transport: NapCatApiTransport | None = None

    @property
    def self_id(self) -> str:
        return self.config.self_id

    def bind_api_transport(self, transport: NapCatApiTransport | None) -> None:
        self._api_transport = transport

    def request(
        self,
        endpoint: str,
        payload: dict[str, Any] | None = None,
        *,
        method: str = "POST",
        timeout: int | float = 30,
    ) -> dict[str, Any]:
        normalized_method = method.upper()
        normalized_payload = payload or {}
        transport = self._api_transport
        if normalized_method == "POST" and transport is not None and transport.available:
            try:
                data = transport.request(
                    endpoint.lstrip("/"),
                    normalized_payload,
                    timeout=timeout,
                )
            except NapCatApiTransportUnavailable:
                # 请求尚未提交，连接切换期间可以安全回退 HTTP。
                pass
            except NapCatApiTransportError as exc:
                # 已提交的动作不自动切换 HTTP，避免发送消息等动作被重复执行。
                raise CaptExceptions.out_ep(
                    ErrorType.Connect_Error,
                    f"NapCat WebSocket 请求失败: {endpoint}: {exc}",
                ) from exc
            else:
                return self._validate_response(data)

        return self._request_http(
            endpoint,
            normalized_payload,
            method=normalized_method,
            timeout=timeout,
        )

    def _request_http(
        self,
        endpoint: str,
        payload: dict[str, Any],
        *,
        method: str,
        timeout: int | float,
    ) -> dict[str, Any]:
        url = self.config.http_url + endpoint
        try:
            if method == "GET":
                resp = self.session.get(url, headers=self.config.http_headers, params=payload, timeout=timeout)
            else:
                resp = self.session.post(url, headers=self.config.http_headers, json=payload, timeout=timeout)
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as exc:
            raise CaptExceptions.out_ep(ErrorType.Connect_Error, f"NapCat HTTP 请求失败: {endpoint}: {exc}") from exc
        except ValueError as exc:
            raise CaptExceptions.out_ep(ErrorType.None_Data_Error, f"NapCat 响应不是 JSON: {endpoint}") from exc

        return self._validate_response(data)

    @staticmethod
    def _validate_response(data: dict[str, Any]) -> dict[str, Any]:
        if isinstance(data, dict) and data.get("status") == "failed":
            raise CaptExceptions.out_ep(ErrorType.Connect_Error, data.get("message", data))
        return data

    @staticmethod
    def data_of(resp: dict[str, Any], default: Any = None) -> Any:
        return resp.get("data", default) if isinstance(resp, dict) else default
