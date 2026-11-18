"""
WBI 签名工具。

算法参考：
https://github.com/ChaceQC/bilibili-API-collect/blob/master/docs/misc/sign/wbi.md
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import reduce
from hashlib import md5
import time
from typing import Any
import urllib.parse

import requests


NAV_API = "https://api.bilibili.com/x/web-interface/nav"
DEFAULT_TIMEOUT = (5, 20)
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.bilibili.com/",
}

# 打乱映射表
MIXIN_KEY_ENC_TAB = [
    46,
    47,
    18,
    2,
    53,
    8,
    23,
    32,
    15,
    50,
    10,
    31,
    58,
    3,
    45,
    35,
    27,
    43,
    5,
    49,
    33,
    9,
    42,
    19,
    29,
    28,
    14,
    39,
    12,
    38,
    41,
    13,
    37,
    48,
    7,
    16,
    24,
    55,
    40,
    61,
    26,
    17,
    0,
    1,
    60,
    51,
    30,
    4,
    22,
    25,
    54,
    21,
    56,
    59,
    6,
    63,
    57,
    62,
    11,
    36,
    20,
    34,
    44,
    52,
]

# 兼容旧代码中使用的常量名。
mixinKeyEncTab = MIXIN_KEY_ENC_TAB


class WbiError(RuntimeError):
    """WBI 参数或接口返回异常。"""


class WbiLoginRequired(WbiError):
    """cookies.txt 中的登录态不存在或已经失效。"""


def get_mixin_key(orig: str) -> str:
    """对 img_key 和 sub_key 进行字符顺序打乱编码。"""

    if len(orig) < 64:
        raise WbiError("WBI key 长度异常")
    return reduce(lambda value, index: value + orig[index], MIXIN_KEY_ENC_TAB, "")[:32]


def getMixinKey(orig: str) -> str:
    """兼容旧函数名。"""

    return get_mixin_key(orig)


def enc_wbi(
    params: Mapping[str, Any],
    img_key: str,
    sub_key: str,
    *,
    timestamp: int | None = None,
) -> dict[str, str | int]:
    """为请求参数添加 ``wts`` 与 ``w_rid``。"""

    mixin_key = get_mixin_key(img_key + sub_key)
    normalized: dict[str, str | int] = {
        str(key): "".join(character for character in str(value) if character not in "!'()*")
        for key, value in params.items()
    }
    normalized["wts"] = round(time.time()) if timestamp is None else int(timestamp)
    normalized = dict(sorted(normalized.items()))
    query = urllib.parse.urlencode(normalized)
    normalized["w_rid"] = md5((query + mixin_key).encode("utf-8")).hexdigest()
    return normalized


def encWbi(params: Mapping[str, Any], img_key: str, sub_key: str) -> dict[str, str | int]:
    """兼容旧函数名。"""

    return enc_wbi(params, img_key, sub_key)


def get_wbi_keys(
    *,
    session: requests.Session | None = None,
    headers: Mapping[str, str] | None = None,
    require_login: bool = False,
    timeout: int | float | tuple[int | float, int | float] = DEFAULT_TIMEOUT,
) -> tuple[str, str]:
    """通过 nav 接口获取最新的 ``img_key`` 与 ``sub_key``。

    传入 ``session`` 后会复用其中从 ``cookies.txt`` 加载的 Cookie。视频
    播放地址需要登录态时，应同时传入 ``require_login=True``。
    """

    request_headers = dict(DEFAULT_HEADERS)
    if headers:
        request_headers.update(headers)
    requester = session or requests.Session()
    should_close = session is None
    try:
        response = requester.get(NAV_API, headers=request_headers, timeout=timeout)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise WbiError(f"获取 WBI key 失败：{exc}") from exc
    finally:
        if should_close:
            requester.close()

    if not isinstance(payload, dict):
        raise WbiError("获取 WBI key 失败：响应格式错误")
    code = payload.get("code")
    data = payload.get("data")
    if code not in (0, -101) or not isinstance(data, dict):
        message = payload.get("message") or "未知错误"
        raise WbiError(f"获取 WBI key 失败：{message}（code={code}）")
    if require_login and not data.get("isLogin"):
        raise WbiLoginRequired("cookies.txt 中的 B 站登录态已失效，请更新 Cookie")

    wbi_img = data.get("wbi_img")
    if not isinstance(wbi_img, dict):
        raise WbiError("获取 WBI key 失败：响应中缺少 wbi_img")
    img_url = str(wbi_img.get("img_url") or "")
    sub_url = str(wbi_img.get("sub_url") or "")
    if not img_url or not sub_url:
        raise WbiError("获取 WBI key 失败：img_url 或 sub_url 为空")

    img_key = img_url.rsplit("/", 1)[-1].split(".", 1)[0]
    sub_key = sub_url.rsplit("/", 1)[-1].split(".", 1)[0]
    if not img_key or not sub_key:
        raise WbiError("获取 WBI key 失败：无法解析 key")
    return img_key, sub_key


def getWbiKeys(
    *,
    session: requests.Session | None = None,
    headers: Mapping[str, str] | None = None,
    require_login: bool = False,
    timeout: int | float | tuple[int | float, int | float] = DEFAULT_TIMEOUT,
) -> tuple[str, str]:
    """兼容旧函数名。"""

    return get_wbi_keys(
        session=session,
        headers=headers,
        require_login=require_login,
        timeout=timeout,
    )


def get_w_rid_and_wts(
    other_data_dict: Mapping[str, Any],
    *,
    session: requests.Session | None = None,
    headers: Mapping[str, str] | None = None,
    require_login: bool = False,
    timeout: int | float | tuple[int | float, int | float] = DEFAULT_TIMEOUT,
) -> tuple[dict[str, str | int], str]:
    """获取签名参数字典及可直接写入 URL 的 query。"""

    img_key, sub_key = get_wbi_keys(
        session=session,
        headers=headers,
        require_login=require_login,
        timeout=timeout,
    )
    signed_params = enc_wbi(other_data_dict, img_key, sub_key)
    return signed_params, urllib.parse.urlencode(signed_params)
