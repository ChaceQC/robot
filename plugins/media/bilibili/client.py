from __future__ import annotations

from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
import tempfile
import time
from typing import Any

import requests

from plugins.media.bilibili.mp4_muxer import Mp4MuxError, mux_fragmented_mp4
from plugins.media.bilibili.wbi import WbiError, WbiLoginRequired, enc_wbi, get_wbi_keys
from robot_core.foundation.paths import DATA_DIR
from robot_core.observability.logger import get_logger


PLUGIN_DIR = Path(__file__).resolve().parent
DEFAULT_COOKIE_PATH = PLUGIN_DIR / "cookies.txt"
VIDEO_CACHE_DIR = DATA_DIR / "bilibili_video_cache"
VIDEO_INFO_API = "https://api.bilibili.com/x/web-interface/view"
VIDEO_PLAYURL_API = "https://api.bilibili.com/x/player/wbi/playurl"
TARGET_QUALITY = 127
FALLBACK_QUALITY = 32
ALL_DASH_FORMATS = 4048
QUALITY_DESCRIPTIONS = {
    127: "8K 超高清",
    120: "4K 超清",
    116: "1080P60 高帧率",
    112: "1080P+ 高码率",
    80: "1080P 高清",
    74: "720P60 高帧率",
    64: "720P 高清",
    32: "480P 清晰",
    16: "360P 流畅",
    6: "240P 极速",
}
STANDARD_QUALITY_IDS = frozenset(QUALITY_DESCRIPTIONS)
MAX_VIDEO_BYTES = 200 * 1024 * 1024
REQUEST_TIMEOUT = (5, 30)
DOWNLOAD_TIMEOUT = (10, 300)
PROBE_TIMEOUT = (2, 5)
PROBE_MAX_WORKERS = 4
PROBE_TRACK_MAX_WORKERS = 2
DEFAULT_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Origin": "https://www.bilibili.com",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
}


log = get_logger("plugin.media.bilibili")


class BilibiliError(RuntimeError):
    """B 站视频获取失败。"""


class BilibiliCookieError(BilibiliError):
    """Cookie 文件缺失、为空或登录态失效。"""


class BilibiliQualityError(BilibiliError):
    """接口没有返回任何可发送的清晰度。"""


class BilibiliFileTooLarge(BilibiliError):
    """视频超过 QQ 侧允许发送的大小。"""


@dataclass(frozen=True, slots=True)
class BilibiliStream:
    urls: tuple[str, ...]
    audio_urls: tuple[str, ...]
    size_bytes: int | None
    quality: int
    requested_quality: int
    quality_description: str
    format_name: str
    transport: str
    available_qualities: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class BilibiliVideo:
    info: dict[str, Any]
    page: dict[str, Any]
    stream: BilibiliStream
    fallback_reason: str | None = None


def ck_str_to_dict(cookie_header: str) -> dict[str, str]:
    """将浏览器 Cookie 请求头转换为 requests 可用的字典。"""

    cookies: dict[str, str] = {}
    for item in cookie_header.split(";"):
        name, separator, value = item.strip().partition("=")
        if separator and name:
            cookies[name] = value
    return cookies


def get_saved_cookies(cookie_path: str | Path = DEFAULT_COOKIE_PATH) -> dict[str, str]:
    """从 ``cookies.txt`` 的 ``cookie:...`` 行读取登录 Cookie。"""

    path = Path(cookie_path)
    try:
        content = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise BilibiliCookieError(f"无法读取 B 站 Cookie 文件：{path}") from exc

    settings: dict[str, str] = {}
    for raw_line in content.splitlines():
        key, separator, value = raw_line.partition(":")
        if separator:
            settings[key.strip().lower()] = value.strip()

    cookie_header = settings.get("cookie", "")
    if not cookie_header:
        raise BilibiliCookieError("cookies.txt 中缺少 cookie 配置")
    cookies = ck_str_to_dict(cookie_header)
    if not cookies.get("SESSDATA"):
        raise BilibiliCookieError("cookies.txt 中缺少 SESSDATA")
    return cookies


def format_file_size(size_bytes: int | None) -> str:
    if size_bytes is None:
        return "未知"
    return f"{size_bytes / (1024 * 1024):.1f} MB"


class BilibiliClient:
    """使用 cookies.txt 登录态获取 B 站标准分辨率档位视频。"""

    def __init__(
        self,
        *,
        cookie_path: str | Path = DEFAULT_COOKIE_PATH,
        cookies: Mapping[str, str] | None = None,
        session: requests.Session | None = None,
    ) -> None:
        self.session = session or requests.Session()
        self._owns_session = session is None
        self._wbi_keys: tuple[str, str] | None = None
        self.session.headers.update(DEFAULT_HEADERS)
        self.session.cookies.update(
            dict(cookies)
            if cookies is not None
            else get_saved_cookies(cookie_path)
        )

    def __enter__(self) -> BilibiliClient:
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_session:
            self.session.close()

    @staticmethod
    def canonical_url(bvid: str) -> str:
        return f"https://www.bilibili.com/video/{bvid}/"

    def get_video(
        self,
        bvid: str,
        *,
        page_number: int = 1,
        max_bytes: int = MAX_VIDEO_BYTES,
    ) -> BilibiliVideo:
        started = time.perf_counter()
        log.info(
            "bilibili_stage=get_video_start bvid=%s page=%s",
            bvid,
            page_number,
        )
        info = self._request_data(
            VIDEO_INFO_API,
            params={"bvid": bvid},
            bvid=bvid,
            action="获取视频信息",
        )
        page = self._select_page(info, page_number)
        log.info(
            "bilibili_stage=page_selected bvid=%s page=%s cid=%s",
            bvid,
            page.get("page"),
            page.get("cid"),
        )
        img_key, sub_key = self._get_wbi_keys(bvid)
        stream = self._get_stream(
            bvid=bvid,
            cid=page["cid"],
            quality=TARGET_QUALITY,
            img_key=img_key,
            sub_key=sub_key,
        )
        fallback_reason: str | None = None
        if stream.size_bytes is not None and stream.size_bytes > max_bytes:
            log.info(
                "bilibili_stage=quality_downgrade_start bvid=%s from_quality=%s "
                "size_bytes=%s max_bytes=%s",
                bvid,
                stream.quality,
                stream.size_bytes,
                max_bytes,
            )
            fallback_qualities = self._fallback_quality_candidates(stream)
            fallback_stream: BilibiliStream | None = None
            last_error: BilibiliError | None = None
            for fallback_quality in fallback_qualities:
                log.info(
                    "bilibili_stage=quality_downgrade_candidate_start bvid=%s "
                    "requested_quality=%s",
                    bvid,
                    fallback_quality,
                )
                try:
                    candidate = self._get_stream(
                        bvid=bvid,
                        cid=page["cid"],
                        quality=fallback_quality,
                        img_key=img_key,
                        sub_key=sub_key,
                    )
                except BilibiliError as exc:
                    last_error = exc
                    log.warning(
                        "bilibili_stage=quality_downgrade_candidate_failed bvid=%s "
                        "requested_quality=%s error_type=%s",
                        bvid,
                        fallback_quality,
                        type(exc).__name__,
                    )
                    continue

                fallback_stream = candidate
                if candidate.size_bytes is None or candidate.size_bytes <= max_bytes:
                    log.info(
                        "bilibili_stage=quality_downgrade_candidate_selected bvid=%s "
                        "requested_quality=%s actual_quality=%s size_bytes=%s",
                        bvid,
                        fallback_quality,
                        candidate.quality,
                        candidate.size_bytes,
                    )
                    break
                log.info(
                    "bilibili_stage=quality_downgrade_candidate_rejected bvid=%s "
                    "requested_quality=%s actual_quality=%s size_bytes=%s max_bytes=%s",
                    bvid,
                    fallback_quality,
                    candidate.quality,
                    candidate.size_bytes,
                    max_bytes,
                )

            if fallback_stream is None:
                if last_error is not None:
                    raise last_error
            else:
                stream = fallback_stream
                fallback_reason = "size"
        video = BilibiliVideo(
            info=info,
            page=page,
            stream=stream,
            fallback_reason=fallback_reason,
        )
        log.info(
            "bilibili_stage=get_video_done bvid=%s transport=%s quality=%s "
            "size_bytes=%s elapsed=%.3fs",
            bvid,
            stream.transport,
            stream.quality,
            stream.size_bytes,
            time.perf_counter() - started,
        )
        return video

    @staticmethod
    def _fallback_quality_candidates(stream: BilibiliStream) -> tuple[int, ...]:
        if stream.available_qualities:
            return tuple(
                quality
                for quality in stream.available_qualities
                if quality < stream.quality
            )
        if stream.quality > FALLBACK_QUALITY:
            return (FALLBACK_QUALITY,)
        return ()

    def downgrade_video(self, video: BilibiliVideo, *, bvid: str) -> BilibiliVideo:
        """将未知大小但下载超限的高画质流降级为 480P。"""

        if video.stream.quality <= FALLBACK_QUALITY:
            return video
        img_key, sub_key = self._get_wbi_keys(bvid)
        stream = self._get_stream(
            bvid=bvid,
            cid=video.page["cid"],
            quality=FALLBACK_QUALITY,
            img_key=img_key,
            sub_key=sub_key,
        )
        return BilibiliVideo(
            info=video.info,
            page=video.page,
            stream=stream,
            fallback_reason="size",
        )

    def _get_wbi_keys(self, bvid: str) -> tuple[str, str]:
        if self._wbi_keys is not None:
            log.info("bilibili_stage=wbi_cache_hit bvid=%s", bvid)
            return self._wbi_keys
        started = time.perf_counter()
        log.info("bilibili_stage=wbi_start bvid=%s", bvid)
        try:
            self._wbi_keys = get_wbi_keys(
                session=self.session,
                headers=self._referer_headers(bvid),
                require_login=True,
                timeout=REQUEST_TIMEOUT,
            )
        except WbiLoginRequired as exc:
            raise BilibiliCookieError(str(exc)) from exc
        except WbiError as exc:
            raise BilibiliError(str(exc)) from exc
        log.info(
            "bilibili_stage=wbi_done bvid=%s elapsed=%.3fs",
            bvid,
            time.perf_counter() - started,
        )
        return self._wbi_keys

    def _get_stream(
        self,
        *,
        bvid: str,
        cid: int,
        quality: int,
        img_key: str,
        sub_key: str,
    ) -> BilibiliStream:
        progressive: BilibiliStream | None = None
        progressive_error: BilibiliError | None = None
        try:
            progressive = self._request_progressive_stream(
                bvid=bvid,
                cid=cid,
                quality=quality,
                img_key=img_key,
                sub_key=sub_key,
            )
        except BilibiliError as exc:
            progressive_error = exc
        if progressive is not None and progressive.quality not in STANDARD_QUALITY_IDS:
            progressive = None

        if progressive is not None and progressive.quality >= quality:
            return progressive

        try:
            dash = self._request_dash_stream(
                bvid=bvid,
                cid=cid,
                quality=quality,
                img_key=img_key,
                sub_key=sub_key,
            )
        except BilibiliError:
            if progressive is not None:
                return progressive
            raise
        if dash is not None and (progressive is None or dash.quality > progressive.quality):
            return dash
        if progressive is not None:
            return progressive
        raise progressive_error or BilibiliError("没有可用的视频流")

    def _request_progressive_stream(
        self,
        *,
        bvid: str,
        cid: int,
        quality: int,
        img_key: str,
        sub_key: str,
    ) -> BilibiliStream:
        params = enc_wbi(
            {
                "bvid": bvid,
                "cid": cid,
                "qn": quality,
                "fnver": 0,
                "fnval": 1,
                "fourk": 1,
            },
            img_key,
            sub_key,
        )
        play_data = self._request_data(
            VIDEO_PLAYURL_API,
            params=params,
            bvid=bvid,
            action=f"获取 qn={quality} 视频地址",
        )
        return self._parse_progressive_stream(play_data, requested_quality=quality)

    def _request_dash_stream(
        self,
        *,
        bvid: str,
        cid: int,
        quality: int,
        img_key: str,
        sub_key: str,
    ) -> BilibiliStream | None:
        params = enc_wbi(
            {
                "bvid": bvid,
                "cid": cid,
                "qn": quality,
                "fnver": 0,
                "fnval": ALL_DASH_FORMATS,
                "fourk": 1,
            },
            img_key,
            sub_key,
        )
        play_data = self._request_data(
            VIDEO_PLAYURL_API,
            params=params,
            bvid=bvid,
            action="获取 DASH 视频地址",
        )
        return self._parse_dash_stream(
            play_data,
            bvid=bvid,
            requested_quality=quality,
        )

    def download_video(
        self,
        video: BilibiliVideo,
        *,
        bvid: str,
        max_bytes: int = MAX_VIDEO_BYTES,
    ) -> Path:
        stream = video.stream
        started = time.perf_counter()
        log.info(
            "bilibili_stage=download_start bvid=%s transport=%s quality=%s "
            "size_bytes=%s",
            bvid,
            stream.transport,
            stream.quality,
            stream.size_bytes,
        )
        quality_name = stream.quality_description or f"qn={stream.quality}"
        if stream.size_bytes is not None and stream.size_bytes > max_bytes:
            log.warning(
                "bilibili_stage=download_rejected bvid=%s reason=size_limit "
                "size_bytes=%s max_bytes=%s elapsed=%.3fs",
                bvid,
                stream.size_bytes,
                max_bytes,
                time.perf_counter() - started,
            )
            raise BilibiliFileTooLarge(
                f"{quality_name}视频大小为 {format_file_size(stream.size_bytes)}，超过 200 MB"
            )

        if stream.audio_urls:
            output_path = self._download_dash_video(
                video,
                bvid=bvid,
                max_bytes=max_bytes,
            )
        else:
            output_path = self._download_progressive_video(
                video,
                bvid=bvid,
                max_bytes=max_bytes,
            )
        log.info(
            "bilibili_stage=download_done bvid=%s bytes=%s elapsed=%.3fs",
            bvid,
            output_path.stat().st_size,
            time.perf_counter() - started,
        )
        return output_path

    def _download_progressive_video(
        self,
        video: BilibiliVideo,
        *,
        bvid: str,
        max_bytes: int,
    ) -> Path:
        stream = video.stream
        return self._download_source(
            stream.urls,
            bvid=bvid,
            max_bytes=max_bytes,
            suffix=".mp4",
            label=stream.quality_description,
        )

    def _download_dash_video(
        self,
        video: BilibiliVideo,
        *,
        bvid: str,
        max_bytes: int,
    ) -> Path:
        stream = video.stream
        video_path: Path | None = None
        audio_path: Path | None = None
        output_path: Path | None = None
        completed = False
        started = time.perf_counter()
        log.info("bilibili_stage=dash_download_start bvid=%s", bvid)
        try:
            video_path = self._download_source(
                stream.urls,
                bvid=bvid,
                max_bytes=max_bytes,
                suffix=".video.m4s",
                label=f"{stream.quality_description}视频轨",
            )
            log.info(
                "bilibili_stage=dash_video_track_done bvid=%s bytes=%s elapsed=%.3fs",
                bvid,
                video_path.stat().st_size,
                time.perf_counter() - started,
            )
            remaining = max_bytes - video_path.stat().st_size
            if remaining <= 0:
                raise BilibiliFileTooLarge(
                    f"{stream.quality_description}视频超过 {format_file_size(max_bytes)}"
                )
            audio_path = self._download_source(
                stream.audio_urls,
                bvid=bvid,
                max_bytes=remaining,
                suffix=".audio.m4s",
                label="音频轨",
            )
            log.info(
                "bilibili_stage=dash_audio_track_done bvid=%s bytes=%s elapsed=%.3fs",
                bvid,
                audio_path.stat().st_size,
                time.perf_counter() - started,
            )

            VIDEO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="wb",
                prefix=f"robot_bilibili_{bvid}_",
                suffix=".mp4",
                dir=VIDEO_CACHE_DIR,
                delete=False,
            ) as file:
                output_path = Path(file.name)
            mux_started = time.perf_counter()
            log.info("bilibili_stage=dash_mux_start bvid=%s", bvid)
            mux_fragmented_mp4(video_path, audio_path, output_path)
            log.info(
                "bilibili_stage=dash_mux_done bvid=%s bytes=%s elapsed=%.3fs",
                bvid,
                output_path.stat().st_size,
                time.perf_counter() - mux_started,
            )
            if output_path.stat().st_size > max_bytes:
                raise BilibiliFileTooLarge(
                    f"{stream.quality_description}视频大小为 "
                    f"{format_file_size(output_path.stat().st_size)}，超过 200 MB"
                )
            completed = True
            result = output_path.resolve()
            log.info(
                "bilibili_stage=dash_download_done bvid=%s bytes=%s elapsed=%.3fs",
                bvid,
                result.stat().st_size,
                time.perf_counter() - started,
            )
            return result
        except Mp4MuxError as exc:
            log.warning(
                "bilibili_stage=dash_mux_failed bvid=%s error_type=%s elapsed=%.3fs",
                bvid,
                type(exc).__name__,
                time.perf_counter() - started,
            )
            raise BilibiliError(f"DASH 音视频封装失败：{exc}") from exc
        finally:
            if video_path is not None:
                video_path.unlink(missing_ok=True)
            if audio_path is not None:
                audio_path.unlink(missing_ok=True)
            if output_path is not None and not completed:
                output_path.unlink(missing_ok=True)

    def _download_source(
        self,
        urls: tuple[str, ...],
        *,
        bvid: str,
        max_bytes: int,
        suffix: str,
        label: str,
    ) -> Path:
        started = time.perf_counter()
        errors: list[str] = []
        VIDEO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        candidate_count = len(urls)
        log.info(
            "bilibili_stage=download_source_start bvid=%s label=%s candidates=%s",
            bvid,
            label,
            candidate_count,
        )
        for index, url in enumerate(urls, start=1):
            temp_path: Path | None = None
            downloaded = 0
            attempt_started = time.perf_counter()
            log.info(
                "bilibili_stage=download_candidate_start bvid=%s label=%s "
                "candidate=%s/%s timeout=%s",
                bvid,
                label,
                index,
                candidate_count,
                DOWNLOAD_TIMEOUT,
            )
            try:
                with self.session.get(
                    url,
                    headers=self._referer_headers(bvid),
                    stream=True,
                    timeout=DOWNLOAD_TIMEOUT,
                ) as response:
                    response.raise_for_status()
                    content_length = self._positive_int(response.headers.get("Content-Length"))
                    log.info(
                        "bilibili_stage=download_headers bvid=%s label=%s "
                        "candidate=%s/%s status=%s content_length=%s elapsed=%.3fs",
                        bvid,
                        label,
                        index,
                        candidate_count,
                        getattr(response, "status_code", "unknown"),
                        content_length,
                        time.perf_counter() - attempt_started,
                    )
                    if content_length is not None and content_length > max_bytes:
                        raise BilibiliFileTooLarge(
                            f"{label}大小为 {format_file_size(content_length)}，超过限制"
                        )

                    with tempfile.NamedTemporaryFile(
                        mode="wb",
                        prefix=f"robot_bilibili_{bvid}_",
                        suffix=suffix,
                        dir=VIDEO_CACHE_DIR,
                        delete=False,
                    ) as file:
                        temp_path = Path(file.name)
                        for chunk in response.iter_content(chunk_size=1024 * 1024):
                            if not chunk:
                                continue
                            downloaded += len(chunk)
                            if downloaded > max_bytes:
                                raise BilibiliFileTooLarge(
                                    f"{label}超过 {format_file_size(max_bytes)}"
                                )
                            file.write(chunk)

                if temp_path is None or not temp_path.exists() or temp_path.stat().st_size <= 0:
                    raise BilibiliError("下载完成后未生成有效视频文件")
                result = temp_path.resolve()
                log.info(
                    "bilibili_stage=download_source_done bvid=%s label=%s "
                    "candidate=%s/%s bytes=%s elapsed=%.3fs",
                    bvid,
                    label,
                    index,
                    candidate_count,
                    result.stat().st_size,
                    time.perf_counter() - attempt_started,
                )
                return result
            except BilibiliFileTooLarge:
                if temp_path is not None:
                    temp_path.unlink(missing_ok=True)
                log.warning(
                    "bilibili_stage=download_candidate_failed bvid=%s label=%s "
                    "candidate=%s/%s reason=size_limit bytes=%s elapsed=%.3fs",
                    bvid,
                    label,
                    index,
                    candidate_count,
                    downloaded,
                    time.perf_counter() - attempt_started,
                )
                raise
            except (OSError, requests.RequestException, BilibiliError) as exc:
                if temp_path is not None:
                    temp_path.unlink(missing_ok=True)
                errors.append(str(exc))
                log.warning(
                    "bilibili_stage=download_candidate_failed bvid=%s label=%s "
                    "candidate=%s/%s error_type=%s bytes=%s elapsed=%.3fs",
                    bvid,
                    label,
                    index,
                    candidate_count,
                    type(exc).__name__,
                    downloaded,
                    time.perf_counter() - attempt_started,
                )

        detail = errors[-1] if errors else "没有可用的视频地址"
        log.warning(
            "bilibili_stage=download_source_failed bvid=%s label=%s candidates=%s "
            "elapsed=%.3fs",
            bvid,
            label,
            candidate_count,
            time.perf_counter() - started,
        )
        raise BilibiliError(f"{label}下载失败：{detail}")

    def _request_data(
        self,
        url: str,
        *,
        params: Mapping[str, Any],
        bvid: str,
        action: str,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        log.info(
            "bilibili_stage=api_start bvid=%s action=%s timeout=%s",
            bvid,
            action,
            REQUEST_TIMEOUT,
        )
        try:
            response = self.session.get(
                url,
                params=dict(params),
                headers=self._referer_headers(bvid),
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            log.warning(
                "bilibili_stage=api_failed bvid=%s action=%s error_type=%s "
                "elapsed=%.3fs",
                bvid,
                action,
                type(exc).__name__,
                time.perf_counter() - started,
            )
            raise BilibiliError(f"{action}失败：{exc}") from exc

        if not isinstance(payload, dict):
            log.warning(
                "bilibili_stage=api_failed bvid=%s action=%s reason=invalid_payload "
                "elapsed=%.3fs",
                bvid,
                action,
                time.perf_counter() - started,
            )
            raise BilibiliError(f"{action}失败：响应格式错误")
        code = payload.get("code")
        data = payload.get("data")
        if code != 0 or not isinstance(data, dict):
            log.warning(
                "bilibili_stage=api_failed bvid=%s action=%s code=%s elapsed=%.3fs",
                bvid,
                action,
                code,
                time.perf_counter() - started,
            )
            message = payload.get("message") or "未知错误"
            raise BilibiliError(f"{action}失败：{message}（code={code}）")
        log.info(
            "bilibili_stage=api_done bvid=%s action=%s status=%s response_bytes=%s "
            "elapsed=%.3fs",
            bvid,
            action,
            getattr(response, "status_code", "unknown"),
            len(getattr(response, "content", b"")),
            time.perf_counter() - started,
        )
        return data

    @staticmethod
    def _select_page(info: Mapping[str, Any], page_number: int) -> dict[str, Any]:
        pages = info.get("pages")
        if not isinstance(pages, list) or not pages:
            cid = BilibiliClient._positive_int(info.get("cid"))
            if cid is None:
                raise BilibiliError("视频信息中缺少 cid")
            return {"cid": cid, "page": 1, "part": info.get("title") or ""}

        normalized_page = max(1, int(page_number))
        for page in pages:
            if (
                isinstance(page, dict)
                and BilibiliClient._positive_int(page.get("page"))
                == normalized_page
            ):
                cid = BilibiliClient._positive_int(page.get("cid"))
                if cid is None:
                    break
                selected = dict(page)
                selected["cid"] = cid
                return selected
        raise BilibiliError(f"该视频不存在第 {normalized_page} P")

    @staticmethod
    def _parse_progressive_stream(
        data: Mapping[str, Any],
        *,
        requested_quality: int,
    ) -> BilibiliStream:
        quality = BilibiliClient._positive_int(data.get("quality")) or 0
        quality_map = BilibiliClient._quality_map(data)

        if quality <= 0:
            raise BilibiliQualityError("B 站没有返回可用的视频清晰度")

        durl = data.get("durl")
        requested = QUALITY_DESCRIPTIONS.get(
            requested_quality,
            f"qn={requested_quality}",
        )
        if not isinstance(durl, list) or not durl or not isinstance(durl[0], dict):
            raise BilibiliError(f"{requested} 接口响应中缺少 MP4 地址")
        if len(durl) != 1:
            raise BilibiliError("该视频返回了多个旧式分段，暂时无法作为单个视频发送")

        item = durl[0]
        primary_url = str(item.get("url") or "")
        backup_urls = item.get("backup_url")
        urls = [primary_url] if primary_url else []
        if isinstance(backup_urls, list):
            urls.extend(str(url) for url in backup_urls if url)
        if not urls:
            raise BilibiliError(f"{requested} 接口响应中的视频地址为空")

        return BilibiliStream(
            urls=tuple(dict.fromkeys(urls)),
            audio_urls=(),
            size_bytes=BilibiliClient._positive_int(item.get("size")),
            quality=quality,
            requested_quality=requested_quality,
            quality_description=quality_map.get(
                quality,
                QUALITY_DESCRIPTIONS.get(quality, f"qn={quality}"),
            ),
            format_name=str(data.get("format") or "mp4"),
            transport="progressive",
        )

    def _parse_dash_stream(
        self,
        data: Mapping[str, Any],
        *,
        bvid: str,
        requested_quality: int,
    ) -> BilibiliStream | None:
        dash = data.get("dash")
        if not isinstance(dash, dict):
            return None
        videos = dash.get("video")
        if not isinstance(videos, list):
            return None

        candidates = [
            item
            for item in videos
            if isinstance(item, dict)
            and (self._positive_int(item.get("id")) or 0) in STANDARD_QUALITY_IDS
            and (self._positive_int(item.get("id")) or 0) <= requested_quality
        ]
        if not candidates:
            return None
        highest_quality = max(self._positive_int(item.get("id")) or 0 for item in candidates)
        same_quality = [
            item
            for item in candidates
            if self._positive_int(item.get("id")) == highest_quality
        ]
        video_item = min(
            same_quality,
            key=lambda item: (
                self._codec_priority(str(item.get("codecs") or "")),
                -(self._positive_int(item.get("bandwidth")) or 0),
            ),
        )

        audios = dash.get("audio")
        if not isinstance(audios, list) or not audios:
            dolby = dash.get("dolby")
            audios = dolby.get("audio") if isinstance(dolby, dict) else None
        if not isinstance(audios, list) or not audios:
            return None
        audio_items = [item for item in audios if isinstance(item, dict)]
        if not audio_items:
            return None
        audio_item = max(
            audio_items,
            key=lambda item: self._positive_int(item.get("bandwidth")) or 0,
        )

        video_urls = self._stream_urls(video_item)
        audio_urls = self._stream_urls(audio_item)
        if not video_urls or not audio_urls:
            return None
        with ThreadPoolExecutor(
            max_workers=PROBE_TRACK_MAX_WORKERS,
            thread_name_prefix="bilibili-track-probe",
        ) as executor:
            video_probe = executor.submit(
                self._probe_urls,
                video_urls,
                bvid=bvid,
                track="video",
            )
            audio_probe = executor.submit(
                self._probe_urls,
                audio_urls,
                bvid=bvid,
                track="audio",
            )
            video_urls, video_size = video_probe.result()
            audio_urls, audio_size = audio_probe.result()
        total_size = (
            video_size + audio_size
            if video_size is not None and audio_size is not None
            else None
        )
        quality_map = self._quality_map(data)
        video_codec = str(video_item.get("codecs") or "unknown")
        audio_codec = str(audio_item.get("codecs") or "unknown")
        return BilibiliStream(
            urls=video_urls,
            audio_urls=audio_urls,
            size_bytes=total_size,
            quality=highest_quality,
            requested_quality=requested_quality,
            quality_description=quality_map.get(
                highest_quality,
                QUALITY_DESCRIPTIONS.get(highest_quality, f"qn={highest_quality}"),
            ),
            format_name=f"dash/{video_codec}+{audio_codec}",
            transport="dash",
            available_qualities=self._available_quality_ids(
                data,
                actual_quality=highest_quality,
            ),
        )

    def _probe_url(
        self,
        url: str,
        *,
        bvid: str,
        track: str,
        candidate_index: int,
        candidate_count: int,
    ) -> tuple[str, int | None]:
        started = time.perf_counter()
        log.info(
            "bilibili_stage=probe_candidate_start bvid=%s track=%s "
            "candidate=%s/%s timeout=%s",
            bvid,
            track,
            candidate_index + 1,
            candidate_count,
            PROBE_TIMEOUT,
        )
        headers = self._referer_headers(bvid)
        headers["Range"] = "bytes=0-0"
        try:
            with self.session.get(
                url,
                headers=headers,
                stream=True,
                timeout=PROBE_TIMEOUT,
            ) as response:
                response.raise_for_status()
                content_range = str(response.headers.get("Content-Range") or "")
                total_size = None
                if "/" in content_range:
                    total_size = self._positive_int(content_range.rsplit("/", 1)[-1])
                if total_size is None:
                    total_size = self._positive_int(response.headers.get("Content-Length"))
                status_code = getattr(response, "status_code", "unknown")
        except requests.RequestException as exc:
            log.warning(
                "bilibili_stage=probe_candidate_failed bvid=%s track=%s "
                "candidate=%s/%s error_type=%s elapsed=%.3fs",
                bvid,
                track,
                candidate_index + 1,
                candidate_count,
                type(exc).__name__,
                time.perf_counter() - started,
            )
            raise
        log.info(
            "bilibili_stage=probe_candidate_done bvid=%s track=%s "
            "candidate=%s/%s status=%s size_bytes=%s elapsed=%.3fs",
            bvid,
            track,
            candidate_index + 1,
            candidate_count,
            status_code,
            total_size,
            time.perf_counter() - started,
        )
        return url, total_size

    def _probe_urls(
        self,
        urls: tuple[str, ...],
        *,
        bvid: str,
        track: str = "stream",
    ) -> tuple[tuple[str, ...], int | None]:
        started = time.perf_counter()
        log.info(
            "bilibili_stage=probe_start bvid=%s track=%s candidates=%s",
            bvid,
            track,
            len(urls),
        )
        if not urls:
            log.info(
                "bilibili_stage=probe_done bvid=%s track=%s success=false "
                "reason=no_candidates elapsed=%.3fs",
                bvid,
                track,
                time.perf_counter() - started,
            )
            return urls, None

        successful: list[tuple[int, str, int | None]] = []
        with ThreadPoolExecutor(
            max_workers=min(len(urls), PROBE_MAX_WORKERS),
            thread_name_prefix="bilibili-probe",
        ) as executor:
            futures = {
                executor.submit(
                    self._probe_url,
                    url,
                    bvid=bvid,
                    track=track,
                    candidate_index=index,
                    candidate_count=len(urls),
                ): url
                for index, url in enumerate(urls)
            }
            for completion_order, future in enumerate(as_completed(futures)):
                try:
                    url, total_size = future.result()
                except requests.RequestException:
                    continue
                successful.append((completion_order, url, total_size))

        if successful:
            _, url, total_size = min(successful, key=lambda item: item[0])
            index = urls.index(url)
            ordered = (url, *urls[:index], *urls[index + 1 :])
            log.info(
                "bilibili_stage=probe_done bvid=%s track=%s success=true "
                "candidate=%s/%s size_bytes=%s elapsed=%.3fs",
                bvid,
                track,
                index + 1,
                len(urls),
                total_size,
                time.perf_counter() - started,
            )
            return tuple(dict.fromkeys(ordered)), total_size
        log.warning(
            "bilibili_stage=probe_done bvid=%s track=%s success=false "
            "candidates=%s elapsed=%.3fs",
            bvid,
            track,
            len(urls),
            time.perf_counter() - started,
        )
        return urls, None

    @staticmethod
    def _stream_urls(item: Mapping[str, Any]) -> tuple[str, ...]:
        primary = str(item.get("baseUrl") or item.get("base_url") or item.get("url") or "")
        backups = item.get("backupUrl") or item.get("backup_url")
        urls = [primary] if primary else []
        if isinstance(backups, list):
            urls.extend(str(url) for url in backups if url)
        return tuple(dict.fromkeys(urls))

    @staticmethod
    def _quality_map(data: Mapping[str, Any]) -> dict[int, str]:
        result: dict[int, str] = {}
        accept_quality = data.get("accept_quality")
        accept_description = data.get("accept_description")
        if isinstance(accept_quality, list) and isinstance(accept_description, list):
            for quality_id, description in zip(accept_quality, accept_description):
                parsed_quality = BilibiliClient._positive_int(quality_id)
                if parsed_quality is not None:
                    result[parsed_quality] = str(description)
        return result

    @staticmethod
    def _available_quality_ids(
        data: Mapping[str, Any],
        *,
        actual_quality: int,
    ) -> tuple[int, ...]:
        qualities = {actual_quality} if actual_quality in STANDARD_QUALITY_IDS else set()
        accepted = data.get("accept_quality")
        if isinstance(accepted, list):
            for value in accepted:
                parsed_quality = BilibiliClient._positive_int(value)
                if parsed_quality in STANDARD_QUALITY_IDS:
                    qualities.add(parsed_quality)
        return tuple(sorted(qualities, reverse=True))

    @staticmethod
    def _codec_priority(codec: str) -> int:
        normalized = codec.lower()
        if normalized.startswith("avc1"):
            return 0
        if normalized.startswith(("hev1", "hvc1")):
            return 1
        if normalized.startswith("av01"):
            return 2
        return 3

    @staticmethod
    def _referer_headers(bvid: str) -> dict[str, str]:
        return {"Referer": BilibiliClient.canonical_url(bvid)}

    @staticmethod
    def _positive_int(value: Any) -> int | None:
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            return None
        return parsed if parsed > 0 else None
