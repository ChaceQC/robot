from __future__ import annotations

import html
import json
from pathlib import Path
import re
import time
from urllib.parse import parse_qs, urljoin, urlparse

import requests

from robot_core.observability.logger import get_logger


BILIBILI_SHORT_URL_RE = re.compile(
    r"https?://(?:b23\.tv|bili2233\.cn)/[0-9A-Za-z_-]+",
    re.IGNORECASE,
)
BILIBILI_VIDEO_URL_RE = re.compile(
    r"https?://(?:(?:www|m)\.)?bilibili\.com/video/(BV[0-9A-Za-z]{10})",
    re.IGNORECASE,
)
DOUYIN_URL_RE = re.compile(
    r"""https?://(?:
        v\.douyin\.com/[0-9A-Za-z_-]+/?
        |
        (?:(?:www|m)\.)?douyin\.com/(?:video|note)/\d{10,}/?
        |
        (?:www\.)?iesdouyin\.com/share/(?:video|note)/\d{10,}/?
    )(?:\?[^\s<>\[\]（）()，。！？"'；;]+)?""",
    re.IGNORECASE | re.VERBOSE,
)
SHORT_URL_TIMEOUT = (2, 5)
SHORT_URL_MAX_REDIRECTS = 5
NAPCAT_VIDEO_UPLOAD_LIMIT_BYTES = 100 * 1024 * 1024

log = get_logger("plugin.media.bilibili")


def is_bilibili_url(url: str) -> int:
    if re.search(r"\[CQ:json,data=(.+)\]", url):
        return 0
    if BILIBILI_SHORT_URL_RE.search(url):
        return 1
    if BILIBILI_VIDEO_URL_RE.search(url):
        return 2
    return 0


def is_dy_url(url: str) -> bool:
    return bool(DOUYIN_URL_RE.search(url))


def get_dy_url(url: str) -> str:
    match = DOUYIN_URL_RE.search(url)
    return match.group(0) if match else ""


def should_send_video_as_file(file_path: str | Path) -> bool:
    return Path(file_path).stat().st_size > NAPCAT_VIDEO_UPLOAD_LIMIT_BYTES


def get_bv(url: str) -> str | None:
    match = BILIBILI_VIDEO_URL_RE.search(url)
    return match.group(1) if match else None


def get_all_url(url: str) -> str | None:
    bvid = get_bv(url)
    return f"https://www.bilibili.com/video/{bvid}" if bvid else None


def get_bilibili_url(text: str) -> str:
    match = BILIBILI_VIDEO_URL_RE.search(text)
    if not match:
        return ""
    start = match.start()
    remainder = text[start:]
    return re.split(r"[\s<>\[\]（）()，。！？\"']+", remainder, maxsplit=1)[0]


def get_bilibili_page(url: str) -> int:
    try:
        raw_page = parse_qs(urlparse(url).query).get("p", ["1"])[0]
        return max(1, int(raw_page))
    except (TypeError, ValueError):
        return 1


def get_long_url(
    url: str,
    *,
    session: requests.Session | None = None,
) -> str:
    match = BILIBILI_SHORT_URL_RE.search(url)
    if not match:
        return ""
    requester = session if session is not None else requests
    current_url = match.group(0)
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
    }

    for hop in range(1, SHORT_URL_MAX_REDIRECTS + 1):
        started = time.perf_counter()
        log.info(
            "bilibili_stage=short_redirect_start hop=%s endpoint=%s",
            hop,
            _url_endpoint(current_url),
        )
        try:
            response = requester.get(
                url=current_url,
                allow_redirects=False,
                headers=headers,
                stream=True,
                timeout=SHORT_URL_TIMEOUT,
            )
        except requests.RequestException as exc:
            log.warning(
                "bilibili_stage=short_redirect_failed hop=%s error_type=%s "
                "elapsed=%.3fs",
                hop,
                type(exc).__name__,
                time.perf_counter() - started,
            )
            raise

        try:
            status_code = getattr(response, "status_code", "unknown")
            location = str(response.headers.get("Location") or "")
            response_url = str(getattr(response, "url", current_url) or current_url)
            next_url = urljoin(current_url, location) if location else response_url
            target_has_bvid = bool(BILIBILI_VIDEO_URL_RE.search(next_url))
            log.info(
                "bilibili_stage=short_redirect_done hop=%s status=%s "
                "has_location=%s target_has_bvid=%s elapsed=%.3fs",
                hop,
                status_code,
                bool(location),
                target_has_bvid,
                time.perf_counter() - started,
            )
        finally:
            close = getattr(response, "close", None)
            if callable(close):
                close()

        if target_has_bvid:
            return next_url
        if status_code not in {301, 302, 303, 307, 308} or not location:
            return response_url
        current_url = next_url

    log.warning(
        "bilibili_stage=short_redirect_failed reason=max_redirects redirects=%s",
        SHORT_URL_MAX_REDIRECTS,
    )
    raise requests.TooManyRedirects(
        f"短链重定向超过 {SHORT_URL_MAX_REDIRECTS} 跳"
    )


def _url_endpoint(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.netloc}{parsed.path}"


def parse_size(size_str: str) -> float:
    match = re.match(r"([0-9.]+)\s*(GB|MB|KB|B)", size_str)
    if not match:
        raise ValueError("Invalid size format")
    value = float(match.group(1))
    unit = match.group(2)
    if unit == "GB":
        return value * 1024
    if unit == "MB":
        return value
    if unit == "KB":
        return value / 1024
    if unit == "B":
        return value / (1024 * 1024)
    raise ValueError("Unknown unit")


def is_greater_than_100mb(size_str: str) -> bool:
    try:
        return parse_size(size_str) > 100
    except ValueError:
        return False


def get_final_file_size(url: str) -> int | None:
    try:
        response = requests.head(url, allow_redirects=True, verify=False)
        size = response.headers.get("Content-Length")
        return int(size) if size else None
    except Exception:
        return None


def parse_cq_json_to_dict(cq_string: str) -> dict | None:
    try:
        match = re.search(r"\[CQ:json,data=(.+)\]", cq_string)
        if not match:
            raise ValueError("不是有效的 CQ:json 格式")
        return json.loads(html.unescape(match.group(1)))
    except Exception:
        return None


def get_bilibili_share_url(raw_msg: str) -> str:
    try:
        raw_data = parse_cq_json_to_dict(raw_msg) or {}
        meta = raw_data.get("meta", {})
        url = meta.get("detail_1", {}).get("qqdocurl", "")
        if not url:
            url = meta.get("news", {}).get("jumpUrl", "")
    except AttributeError:
        return ""
    return url if isinstance(url, str) else ""


def is_bilibili_json(raw_msg: str) -> int:
    return is_bilibili_url(get_bilibili_share_url(raw_msg))
