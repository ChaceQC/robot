from __future__ import annotations

import base64
from dataclasses import dataclass
import json
from pathlib import Path
import re
import tempfile
import time
from typing import Any
from urllib.parse import parse_qs, parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
import requests

from plugins.media.shared.video_utils import get_dy_url
from robot_core.foundation.paths import DATA_DIR
from robot_core.observability.logger import get_logger


DOUYIN_CACHE_DIR = DATA_DIR / "douyin_video_cache"
MAX_VIDEO_BYTES = 200 * 1024 * 1024
REQUEST_TIMEOUT = (5, 30)
SHARE_PAGE_MAX_ATTEMPTS = 3
DOWNLOAD_TIMEOUT = (10, 300)
MOBILE_USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Mobile Safari/537.36"
)
DEFAULT_HEADERS = {
    "User-Agent": MOBILE_USER_AGENT,
    "Accept-Language": "zh-CN,zh;q=0.9",
}
DIRECT_PLAY_API = "https://aweme.snssdk.com/aweme/v1/play/"
ITEM_INFO_API = "https://www.iesdouyin.com/web/api/v2/aweme/iteminfo/"
DIRECT_QUALITY_PROFILES = (
    ("4k", 2160, "4K"),
    ("2k", 1440, "2K 超清"),
    ("1080p", 1080, "1080P 高清"),
    ("720p", 720, "720P 高清"),
    ("540p", 540, "540P"),
    ("480p", 480, "480P 清晰"),
    ("360p", 360, "360P 流畅"),
)
AWEME_ID_RE = re.compile(
    r"(?:/(?:video|note)/|modal_id=)(\d{10,})",
    re.IGNORECASE,
)
log = get_logger("plugin.media.douyin")


class DouyinError(RuntimeError):
    """抖音作品解析或下载失败。"""


class DouyinPageDataError(DouyinError):
    """分享页或回流响应不完整，可以重新获取分享页。"""


class DouyinFileTooLarge(DouyinError):
    """抖音视频超过发送上限。"""


class DouyinUnsupportedError(DouyinError):
    """作品不是可发送的视频。"""


@dataclass(frozen=True, slots=True)
class DouyinStream:
    urls: tuple[str, ...]
    size_bytes: int | None
    bitrate: int
    width: int
    height: int
    quality_rank: int
    quality_label: str


@dataclass(frozen=True, slots=True)
class DouyinVideo:
    aweme_id: str
    original_url: str
    resolved_url: str
    share_url: str
    item: dict[str, Any]
    stream: DouyinStream
    cover_url: str


@dataclass(frozen=True, slots=True)
class DouyinImagePost:
    aweme_id: str
    original_url: str
    resolved_url: str
    share_url: str
    item: dict[str, Any]
    image_urls: tuple[str, ...]


def format_file_size(size_bytes: int | None) -> str:
    if size_bytes is None:
        return "未知"
    return f"{size_bytes / (1024 * 1024):.1f} MB"


class DouyinClient:
    """无需登录态，通过抖音移动分享页获取视频或图文作品。"""

    def __init__(self, *, session: requests.Session | None = None) -> None:
        self.session = session or requests.Session()
        self._owns_session = session is None
        self.session.headers.update(DEFAULT_HEADERS)
        self._landing_response: requests.Response | None = None

    def __enter__(self) -> DouyinClient:
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()

    def close(self) -> None:
        self._landing_response = None
        if self._owns_session:
            self.session.close()

    def get_video(
        self,
        text: str,
        *,
        max_bytes: int = MAX_VIDEO_BYTES,
    ) -> DouyinVideo | DouyinImagePost:
        original_url = get_dy_url(text)
        if not original_url:
            raise DouyinError("消息中没有可识别的抖音作品链接")

        resolved_url, aweme_id = self._resolve_aweme_id(original_url)
        kind = "note" if "/note/" in urlsplit(resolved_url).path.lower() else "video"
        share_url = f"https://www.iesdouyin.com/share/{kind}/{aweme_id}/"
        item = self._get_share_item(
            share_url,
            aweme_id,
            resolved_url=resolved_url,
        )
        if item.get("images"):
            return DouyinImagePost(
                aweme_id=aweme_id,
                original_url=original_url,
                resolved_url=resolved_url,
                share_url=share_url,
                item=item,
                image_urls=self._select_images(item),
            )
        stream = self._select_stream(
            item,
            share_url=share_url,
            max_bytes=max_bytes,
        )
        cover_url = self._select_cover(item)
        return DouyinVideo(
            aweme_id=aweme_id,
            original_url=original_url,
            resolved_url=resolved_url,
            share_url=share_url,
            item=item,
            stream=stream,
            cover_url=cover_url,
        )

    def download_video(
        self,
        video: DouyinVideo,
        *,
        max_bytes: int = MAX_VIDEO_BYTES,
    ) -> Path:
        stream = video.stream
        if stream.size_bytes is not None and stream.size_bytes > max_bytes:
            raise DouyinFileTooLarge(
                f"视频大小为 {format_file_size(stream.size_bytes)}，"
                f"超过 {format_file_size(max_bytes)}"
            )

        DOUYIN_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        errors: list[str] = []
        for url in stream.urls:
            temp_path: Path | None = None
            try:
                with self.session.get(
                    url,
                    headers={"Referer": video.share_url},
                    stream=True,
                    timeout=DOWNLOAD_TIMEOUT,
                ) as response:
                    response.raise_for_status()
                    content_length = self._positive_int(response.headers.get("Content-Length"))
                    if content_length is not None and content_length > max_bytes:
                        raise DouyinFileTooLarge(
                            f"视频大小为 {format_file_size(content_length)}，"
                            f"超过 {format_file_size(max_bytes)}"
                        )

                    with tempfile.NamedTemporaryFile(
                        mode="wb",
                        prefix=f"robot_douyin_{video.aweme_id}_",
                        suffix=".mp4",
                        dir=DOUYIN_CACHE_DIR,
                        delete=False,
                    ) as file:
                        temp_path = Path(file.name)
                        downloaded = 0
                        for chunk in response.iter_content(chunk_size=1024 * 1024):
                            if not chunk:
                                continue
                            downloaded += len(chunk)
                            if downloaded > max_bytes:
                                raise DouyinFileTooLarge(
                                    f"视频超过 {format_file_size(max_bytes)}"
                                )
                            file.write(chunk)

                if temp_path is None or not temp_path.exists() or temp_path.stat().st_size <= 0:
                    raise DouyinError("下载完成后未生成有效视频文件")
                return temp_path.resolve(strict=True)
            except DouyinFileTooLarge:
                if temp_path is not None:
                    temp_path.unlink(missing_ok=True)
                raise
            except (OSError, requests.RequestException, DouyinError) as exc:
                if temp_path is not None:
                    temp_path.unlink(missing_ok=True)
                errors.append(str(exc))

        detail = errors[-1] if errors else "没有可用的视频地址"
        raise DouyinError(f"抖音视频下载失败：{detail}")

    def _resolve_aweme_id(self, url: str) -> tuple[str, str]:
        self._landing_response = None
        direct_id = self._extract_aweme_id(url)
        if direct_id:
            return url, direct_id
        try:
            with self.session.get(
                url,
                allow_redirects=True,
                timeout=REQUEST_TIMEOUT,
            ) as response:
                response.raise_for_status()
                candidates = [response.url]
                for history in reversed(response.history):
                    location = history.headers.get("Location")
                    if location:
                        candidates.append(urljoin(history.url, location))
                    candidates.append(history.url)
                for candidate in candidates:
                    aweme_id = self._extract_aweme_id(candidate)
                    if aweme_id:
                        # 非流式请求的正文已读完，关闭连接后仍可复用。
                        # 从跳转历史找回 ID 时，不缓存最终的首页等无关页面。
                        if self._extract_aweme_id(response.url) == aweme_id:
                            self._landing_response = response
                        return candidate, aweme_id
        except requests.RequestException as exc:
            raise DouyinError(f"抖音短链跳转失败：{exc}") from exc

        raise DouyinError("短链跳转后未找到作品 ID")

    def _get_share_item(
        self,
        share_url: str,
        aweme_id: str,
        *,
        resolved_url: str = "",
    ) -> dict[str, Any]:
        landing_response = self._landing_response
        self._landing_response = None
        for attempt in range(1, SHARE_PAGE_MAX_ATTEMPTS + 1):
            if (
                attempt == 1
                and landing_response is not None
                and self._extract_aweme_id(landing_response.url) == aweme_id
            ):
                response = landing_response
            else:
                try:
                    response = self.session.get(
                        share_url,
                        headers={"Referer": "https://www.iesdouyin.com/"},
                        timeout=REQUEST_TIMEOUT,
                    )
                    response.raise_for_status()
                except requests.RequestException as exc:
                    raise DouyinError(f"获取抖音分享页失败：{exc}") from exc
            try:
                return self._item_from_page(
                    response.text,
                    aweme_id,
                    resolved_url=resolved_url,
                    referer=response.url,
                )
            except DouyinPageDataError as exc:
                endpoint = urlsplit(response.url)
                web_element = BeautifulSoup(response.text, "html.parser").find(
                    id="douyin_reflow_webId"
                )
                # 仅记录结构摘要；不输出页面、Cookie、查询参数或 token 值。
                log.warning(
                    "douyin_stage=share_page_incomplete aweme_id=%s attempt=%s/%s "
                    "endpoint=%s%s status=%s bytes=%s router_marker=%s "
                    "dom_webid_length=%s error=%s",
                    aweme_id, attempt, SHARE_PAGE_MAX_ATTEMPTS,
                    endpoint.hostname, endpoint.path, response.status_code,
                    len(response.content), "window._ROUTER_DATA" in response.text,
                    len(str(web_element.get("webid") or "")) if web_element else 0,
                    exc,
                )
                if attempt == SHARE_PAGE_MAX_ATTEMPTS:
                    raise DouyinError(
                        "抖音分享页暂未返回完整解析数据，多次尝试后仍失败，请稍后重试"
                    ) from exc
            finally:
                response.close()
            time.sleep(0.5 * attempt)

        raise DouyinError("未能获取抖音作品数据")

    def _item_from_page(
        self,
        html: str,
        aweme_id: str,
        *,
        resolved_url: str,
        referer: str,
    ) -> dict[str, Any]:
        router_data = self._parse_router_data(html)
        video_info = self._find_video_info(router_data)
        if isinstance(video_info, dict):
            return self._item_from_info(video_info, aweme_id)

        params = self._reflow_item_params(
            html,
            router_data=router_data,
            resolved_url=resolved_url,
            aweme_id=aweme_id,
        )
        try:
            with self.session.get(
                ITEM_INFO_API,
                params=params,
                headers={
                    "Referer": referer,
                    "Accept": "application/json, text/plain, */*",
                    "Content-Type": "application/json",
                    "Agw-Js-Conv": "str",
                },
                timeout=REQUEST_TIMEOUT,
            ) as item_response:
                item_response.raise_for_status()
                item_info = item_response.json()
        except (requests.RequestException, ValueError) as exc:
            # 刷新整份页面，重新取得配套 web_id/token，避免重复使用失效参数。
            raise DouyinPageDataError("抖音回流接口响应异常，需要刷新分享页") from exc
        if not isinstance(item_info, dict):
            raise DouyinPageDataError("抖音作品接口返回格式错误")
        return self._item_from_info(item_info, aweme_id)

    @classmethod
    def _item_from_info(
        cls,
        video_info: dict[str, Any],
        aweme_id: str,
    ) -> dict[str, Any]:
        status_code = cls._int_value(video_info.get("status_code"))
        if status_code != 0:
            status_message = video_info.get("status_msg") or "未知错误"
            raise DouyinError(
                f"抖音作品数据返回错误：{status_message}（code={status_code}）"
            )

        items = video_info.get("item_list")
        if not isinstance(items, list) or not items:
            raise DouyinError("抖音分享页中没有作品数据")
        for item in items:
            if isinstance(item, dict) and str(item.get("aweme_id") or "") == aweme_id:
                return item
        first = items[0]
        if not isinstance(first, dict):
            raise DouyinError("抖音作品数据格式错误")
        return first

    @classmethod
    def _reflow_item_params(
        cls,
        html: str,
        *,
        router_data: dict[str, Any],
        resolved_url: str,
        aweme_id: str,
    ) -> dict[str, str]:
        soup = BeautifulSoup(html, "html.parser")
        page_data = cls._find_reflow_page_data(router_data)
        web_element = soup.find(id="douyin_reflow_webId")
        web_id = ""
        for value in (
            web_element.get("webid") if web_element else None,
            page_data.get("webId"),
        ):
            candidate = str(value or "").strip()
            if len(candidate) >= 16 and candidate.isascii() and candidate.isdecimal():
                web_id = candidate
                break
        if not web_id:
            raise DouyinPageDataError("抖音分享页中缺少有效 web_id")

        token_config: dict[str, Any] = {}
        tcc_element = soup.find(id="douyin_reflow_tcc")
        if tcc_element is not None:
            raw_config = str(tcc_element.get("tccconfig") or "")
            try:
                tcc_config = json.loads(raw_config)
            except json.JSONDecodeError:
                tcc_config = {}
            if isinstance(tcc_config, dict):
                current = tcc_config.get("token_encry_cooperation")
                if isinstance(current, dict):
                    token_config = current

        token_ids = cls._reflow_token_ids(web_id, token_config)
        token = ""
        for token_id in token_ids:
            token_element = soup.find(id=token_id)
            token = str(
                token_element.get("xsstoken") if token_element else ""
            ).strip()
            if token:
                break
        if not token:
            raise DouyinPageDataError("抖音分享页中缺少有效 reflow token")

        query = parse_qs(urlsplit(resolved_url).query)
        ab_params = page_data.get("abParams")
        select_pool_data = (
            ab_params.get("select_pool_data")
            if isinstance(ab_params, dict)
            else {}
        )
        use_new_select_scope = (
            select_pool_data.get("use_new_select_scope")
            if isinstance(select_pool_data, dict)
            else 0
        )
        return {
            "reflow_source": "reflow_page",
            "web_id": web_id,
            "device_id": web_id,
            "aid": cls._query_value(query, "from_aid") or "1128",
            "from_did": cls._query_value(query, "did"),
            "user_cip": str(
                web_element.get("usercip") if web_element else ""
            ).strip(),
            "use_new_select_scope": str(cls._int_value(use_new_select_scope)),
            "item_ids": aweme_id,
            "aweme_type": cls._query_value(query, "aweme_type"),
            "reflow_id": cls._encrypt_reflow_token(web_id, token),
            "share_scene": cls._query_value(query, "share_scene"),
            "share_token": cls._query_value(query, "share_token"),
            "scene_from": cls._query_value(query, "scene_from"),
        }

    @classmethod
    def _reflow_token_ids(
        cls,
        web_id: str,
        token_config: dict[str, Any],
    ) -> tuple[str, ...]:
        current_key = str(
            token_config.get("fe_key") or "douyin_reflow_token"
        ).strip()
        new_key = str(token_config.get("new_fe_key") or current_key).strip()
        new_key_ratio = cls._int_value(token_config.get("new_fe_key_ratio"))
        bucket = cls._int_value(web_id[-3:])
        selected_key = new_key if bucket < new_key_ratio else current_key
        return tuple(
            dict.fromkeys(
                key
                for key in (
                    selected_key,
                    current_key,
                    "douyin_reflow_token",
                )
                if key
            )
        )

    @staticmethod
    def _encrypt_reflow_token(web_id: str, token: str) -> str:
        key = web_id[:16].encode("utf-8")
        if len(key) != 16:
            raise DouyinError("抖音分享页中的 web_id 无法生成加密参数")
        padder = padding.PKCS7(128).padder()
        padded = padder.update(token.encode("utf-8")) + padder.finalize()
        encryptor = Cipher(
            algorithms.AES(key),
            modes.CBC(key),
        ).encryptor()
        encrypted = encryptor.update(padded) + encryptor.finalize()
        return base64.b64encode(encrypted).decode("ascii")

    @staticmethod
    def _find_reflow_page_data(
        router_data: dict[str, Any],
    ) -> dict[str, Any]:
        loader_data = router_data.get("loaderData")
        if not isinstance(loader_data, dict):
            return {}
        for value in loader_data.values():
            if isinstance(value, dict) and (
                value.get("webId") or value.get("itemId")
            ):
                return value
        return {}

    @staticmethod
    def _query_value(
        query: dict[str, list[str]],
        key: str,
    ) -> str:
        values = query.get(key)
        return str(values[0]) if values else ""

    def _select_stream(
        self,
        item: dict[str, Any],
        *,
        share_url: str,
        max_bytes: int,
    ) -> DouyinStream:
        video = item.get("video")
        if not isinstance(video, dict):
            raise DouyinUnsupportedError("该作品不是视频或未公开播放地址")

        variants = self._stream_variants(video)
        if not variants:
            if item.get("images"):
                raise DouyinUnsupportedError("该链接是抖音图文作品，暂不作为视频发送")
            raise DouyinError("抖音作品中没有可用的视频地址")

        probed: list[DouyinStream] = []
        for variant in variants:
            urls, size_bytes = self._probe_urls(variant.urls, share_url=share_url)
            if not urls:
                continue
            current = DouyinStream(
                urls=urls,
                size_bytes=size_bytes
                if size_bytes is not None
                else variant.size_bytes,
                bitrate=variant.bitrate,
                width=variant.width,
                height=variant.height,
                quality_rank=variant.quality_rank,
                quality_label=variant.quality_label,
            )
            probed.append(current)
            if current.size_bytes is None or current.size_bytes <= max_bytes:
                return current

        if not probed:
            raise DouyinError("抖音作品的所有播放地址均不可用")
        return min(
            probed,
            key=lambda stream: stream.size_bytes
            if stream.size_bytes is not None
            else float("inf"),
        )

    def _stream_variants(self, video: dict[str, Any]) -> list[DouyinStream]:
        entries: list[DouyinStream] = []
        play_addr = video.get("play_addr")
        if isinstance(play_addr, dict):
            uri = str(play_addr.get("uri") or "").strip()
            if uri:
                for ratio, quality_rank, quality_label in DIRECT_QUALITY_PROFILES:
                    entries.append(
                        DouyinStream(
                            urls=(self._direct_play_url(uri, ratio),),
                            size_bytes=None,
                            bitrate=0,
                            width=0,
                            height=0,
                            quality_rank=quality_rank,
                            quality_label=quality_label,
                        )
                    )

        bit_rates = video.get("bit_rate")
        if isinstance(bit_rates, list):
            for entry in bit_rates:
                if not isinstance(entry, dict):
                    continue
                play_addr = entry.get("play_addr")
                if not isinstance(play_addr, dict):
                    continue
                urls = self._address_urls(play_addr)
                if not urls:
                    continue
                width = self._int_value(play_addr.get("width")) or self._int_value(
                    entry.get("width")
                )
                height = self._int_value(play_addr.get("height")) or self._int_value(
                    entry.get("height")
                )
                quality_rank = self._resolution_rank(width, height)
                entries.append(
                    DouyinStream(
                        urls=urls,
                        size_bytes=self._positive_int(play_addr.get("data_size")),
                        bitrate=self._int_value(entry.get("bit_rate")),
                        width=width,
                        height=height,
                        quality_rank=quality_rank,
                        quality_label=self._quality_label(
                            quality_rank,
                            fallback=str(entry.get("gear_name") or ""),
                        ),
                    )
                )

        for key in ("play_addr_h264", "play_addr_265", "play_addr_256", "play_addr"):
            address = video.get(key)
            if not isinstance(address, dict):
                continue
            urls = self._address_urls(address)
            if not urls:
                continue
            width = self._int_value(address.get("width"))
            height = self._int_value(address.get("height"))
            quality_rank = self._resolution_rank(width, height)
            entries.append(
                DouyinStream(
                    urls=urls,
                    size_bytes=self._positive_int(address.get("data_size")),
                    bitrate=0,
                    width=width,
                    height=height,
                    quality_rank=quality_rank,
                    quality_label=self._quality_label(
                        quality_rank,
                        fallback="分享页可用画质",
                    ),
                )
            )

        entries.sort(
            key=lambda stream: (
                stream.quality_rank,
                stream.bitrate,
                stream.width * stream.height,
            ),
            reverse=True,
        )
        result: list[DouyinStream] = []
        seen: set[str] = set()
        for entry in entries:
            identity = entry.urls[0]
            if identity in seen:
                continue
            seen.add(identity)
            result.append(entry)
        return result

    def _address_urls(self, address: dict[str, Any]) -> tuple[str, ...]:
        raw_urls = address.get("url_list") or address.get("urlList")
        if not isinstance(raw_urls, list):
            return ()
        urls = [
            self._no_watermark_url(str(url))
            for url in raw_urls
            if isinstance(url, str) and url
        ]
        return tuple(dict.fromkeys(urls))

    def _probe_urls(
        self,
        urls: tuple[str, ...],
        *,
        share_url: str,
    ) -> tuple[tuple[str, ...], int | None]:
        for index, url in enumerate(urls):
            request_headers = (
                {
                    "Referer": share_url,
                    "Range": "bytes=0-0",
                },
                {"Referer": share_url},
            )
            for headers in request_headers:
                try:
                    with self.session.get(
                        url,
                        headers=headers,
                        allow_redirects=True,
                        stream=True,
                        timeout=REQUEST_TIMEOUT,
                    ) as response:
                        response.raise_for_status()
                        content_range = str(
                            response.headers.get("Content-Range") or ""
                        )
                        size_bytes = None
                        if "/" in content_range:
                            size_bytes = self._positive_int(
                                content_range.rsplit("/", 1)[-1]
                            )
                        if size_bytes is None:
                            size_bytes = self._positive_int(
                                response.headers.get("Content-Length")
                            )
                        final_url = str(response.url)

                    ordered = (
                        final_url,
                        url,
                        *urls[:index],
                        *urls[index + 1 :],
                    )
                    return tuple(dict.fromkeys(ordered)), size_bytes
                except requests.RequestException:
                    continue
        return (), None

    @staticmethod
    def _parse_router_data(html: str) -> dict[str, Any]:
        soup = BeautifulSoup(html, "html.parser")
        for script in soup.find_all("script"):
            content = script.string or script.get_text() or ""
            if "window._ROUTER_DATA" not in content:
                continue
            _, separator, raw = content.partition("=")
            if not separator:
                continue
            raw = raw.strip()
            try:
                data, _ = json.JSONDecoder().raw_decode(raw)
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict):
                return data
        raise DouyinPageDataError("抖音分享页中缺少 _ROUTER_DATA")

    @staticmethod
    def _find_video_info(value: Any) -> dict[str, Any] | None:
        if isinstance(value, dict):
            video_info = value.get("videoInfoRes")
            if isinstance(video_info, dict):
                return video_info
            for child in value.values():
                result = DouyinClient._find_video_info(child)
                if result is not None:
                    return result
        elif isinstance(value, list):
            for child in value:
                result = DouyinClient._find_video_info(child)
                if result is not None:
                    return result
        return None

    @staticmethod
    def _select_images(item: dict[str, Any]) -> tuple[str, ...]:
        images = item.get("images")
        if not isinstance(images, list) or not images:
            raise DouyinError("抖音图文作品中没有图片数据")
        result: list[str] = []
        for index, entry in enumerate(images, start=1):
            urls: list[str] = []
            if isinstance(entry, dict):
                for key in ("url_list", "download_url_list"):
                    values = entry.get(key)
                    if not isinstance(values, list):
                        continue
                    urls.extend(
                        DouyinClient._normalize_asset_url(value)
                        for value in values
                        if isinstance(value, str) and value.strip()
                    )
            url = next(
                (value for value in urls if urlsplit(value).scheme in {"http", "https"}),
                "",
            )
            if not url:
                raise DouyinError(f"抖音图文作品第 {index} 张图片缺少可用地址")
            result.append(url)
        return tuple(result)

    @staticmethod
    def _select_cover(item: dict[str, Any]) -> str:
        video = item.get("video")
        if not isinstance(video, dict):
            return ""
        for key in ("cover", "origin_cover", "dynamic_cover"):
            cover = video.get(key)
            if not isinstance(cover, dict):
                continue
            urls = cover.get("url_list") or cover.get("urlList")
            if not isinstance(urls, list):
                continue
            normalized = [
                DouyinClient._normalize_asset_url(str(url))
                for url in urls
                if isinstance(url, str) and url
            ]
            if not normalized:
                continue
            for url in reversed(normalized):
                if urlsplit(url).path.lower().endswith((".jpg", ".jpeg", ".png")):
                    return url
            return normalized[0]
        return ""

    @staticmethod
    def _direct_play_url(uri: str, ratio: str) -> str:
        query = urlencode(
            {
                "video_id": uri,
                "ratio": ratio,
                "line": "0",
            }
        )
        return f"{DIRECT_PLAY_API}?{query}"

    @staticmethod
    def _resolution_rank(width: int, height: int) -> int:
        if width > 0 and height > 0:
            return min(width, height)
        return max(width, height, 0)

    @staticmethod
    def _quality_label(quality_rank: int, *, fallback: str) -> str:
        if quality_rank >= 2160:
            return "4K 超清"
        if quality_rank >= 1440:
            return "2K 超清"
        if quality_rank >= 1080:
            return "1080P 高清"
        if quality_rank >= 720:
            return "720P 高清"
        if quality_rank >= 540:
            return "540P"
        if quality_rank >= 480:
            return "480P 清晰"
        if quality_rank >= 360:
            return "360P 流畅"
        return fallback or "未知画质"

    @staticmethod
    def _no_watermark_url(url: str) -> str:
        normalized = DouyinClient._normalize_asset_url(url)
        parsed = urlsplit(normalized)
        path = parsed.path.replace("/playwm/", "/play/")
        query_items = []
        for key, value in parse_qsl(parsed.query, keep_blank_values=True):
            if key == "watermark":
                value = "0"
            query_items.append((key, value))
        return urlunsplit(
            (
                parsed.scheme,
                parsed.netloc,
                path,
                urlencode(query_items),
                parsed.fragment,
            )
        )

    @staticmethod
    def _normalize_asset_url(value: str) -> str:
        url = str(value or "").strip()
        if url.startswith("//"):
            return f"https:{url}"
        if url.startswith("http://"):
            return f"https://{url.removeprefix('http://')}"
        return url

    @staticmethod
    def _extract_aweme_id(value: str) -> str | None:
        match = AWEME_ID_RE.search(value)
        return match.group(1) if match else None

    @staticmethod
    def _int_value(value: Any) -> int:
        try:
            return int(float(str(value).strip()))
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _positive_int(value: Any) -> int | None:
        parsed = DouyinClient._int_value(value)
        return parsed if parsed > 0 else None
