from __future__ import annotations

from datetime import datetime
from pathlib import Path
import threading
import time
from typing import Any

import requests

from plugins.media.bilibili.client import (
    BilibiliClient,
    BilibiliCookieError,
    BilibiliError,
    BilibiliFileTooLarge,
    BilibiliVideo,
    FALLBACK_QUALITY,
    format_file_size,
)
from plugins.media.shared.video_utils import (
    get_bilibili_page,
    get_bilibili_url,
    get_bv,
    get_long_url,
    is_bilibili_url,
    should_send_video_as_file,
)
from robot_core.foundation.exceptions import CaptExceptions
from robot_core.foundation.types import Type
from robot_core.observability.logger import get_logger
from robot_core.plugins.runtime.context import PluginContext
from robot_napcat.message import Message
from robot_napcat.reply import Reply


log = get_logger("plugin.media.bilibili")
_SESSION_LOCAL = threading.local()


def _get_bilibili_session() -> requests.Session:
    session = getattr(_SESSION_LOCAL, "session", None)
    if session is None:
        session = requests.Session()
        _SESSION_LOCAL.session = session
    return session


def submit_video(context: PluginContext, msg: Message, url_text: str) -> None:
    group_id = msg.group_id
    if not msg.is_group or group_id is None or group_id not in context.storage.feature_items("bilibili_group"):
        return

    future = context.background_executor.submit(
        _download_and_send, context.reply, group_id, msg.self_id, url_text,
    )
    if future is None:
        context.reply.send_message_once(
            [(Type.Msg.text, "B 站视频解析任务较多，请稍后再试。")],
            group_id=group_id,
        )


def _download_and_send(reply: Reply, group_id: str, self_id: str, url_text: str) -> None:
    video_file: Path | None = None
    started = time.perf_counter()
    completed = False
    session_reused = getattr(_SESSION_LOCAL, "session", None) is not None
    session = _get_bilibili_session()
    log.info(
        "bilibili_stage=handle_start session=%s",
        "reused" if session_reused else "created",
    )
    try:
        resolve_started = time.perf_counter()
        resolved_url = _resolve_video_url(url_text, session=session)
        bvid = get_bv(resolved_url)
        log.info(
            "bilibili_stage=url_resolve_done bvid=%s elapsed=%.3fs",
            bvid or "none",
            time.perf_counter() - resolve_started,
        )
        if not bvid:
            return
        page_number = get_bilibili_page(resolved_url)
        canonical_url = BilibiliClient.canonical_url(bvid)

        with BilibiliClient(session=session) as client:
            video = client.get_video(bvid, page_number=page_number)
            download_started = time.perf_counter()
            log.info(
                "bilibili_stage=download_dispatch_start bvid=%s transport=%s "
                "quality=%s size_bytes=%s",
                bvid,
                video.stream.transport,
                video.stream.quality,
                video.stream.size_bytes,
            )
            try:
                video_file = client.download_video(video, bvid=bvid).resolve(strict=True)
                log.info(
                    "bilibili_stage=download_dispatch_done bvid=%s bytes=%s "
                    "elapsed=%.3fs",
                    bvid,
                    video_file.stat().st_size,
                    time.perf_counter() - download_started,
                )
                media_message = (
                    Type.Msg.file
                    if should_send_video_as_file(video_file)
                    else Type.Msg.video,
                    str(video_file),
                )
            except BilibiliFileTooLarge as exc:
                log.warning(
                    "bilibili_stage=download_dispatch_failed bvid=%s "
                    "reason=size_limit elapsed=%.3fs",
                    bvid,
                    time.perf_counter() - download_started,
                )
                if video.stream.quality > FALLBACK_QUALITY:
                    fallback_started = time.perf_counter()
                    log.info(
                        "bilibili_stage=fallback_start bvid=%s quality=%s",
                        bvid,
                        FALLBACK_QUALITY,
                    )
                    video = client.downgrade_video(video, bvid=bvid)
                    try:
                        video_file = client.download_video(video, bvid=bvid).resolve(strict=True)
                        log.info(
                            "bilibili_stage=fallback_done bvid=%s bytes=%s "
                            "elapsed=%.3fs",
                            bvid,
                            video_file.stat().st_size,
                            time.perf_counter() - fallback_started,
                        )
                        media_message = (
                            Type.Msg.file
                            if should_send_video_as_file(video_file)
                            else Type.Msg.video,
                            str(video_file),
                        )
                    except BilibiliFileTooLarge as fallback_exc:
                        media_message = (Type.Msg.text, f"视频过大，未发送：{fallback_exc}")
                else:
                    media_message = (Type.Msg.text, f"视频过大，未发送：{exc}")

            send_started = time.perf_counter()
            log.info("bilibili_stage=send_start bvid=%s", bvid)
            _send_video_result(
                reply,
                group_id,
                self_id,
                video=video,
                video_url=canonical_url,
                media_message=media_message,
            )
            log.info(
                "bilibili_stage=send_done bvid=%s elapsed=%.3fs",
                bvid,
                time.perf_counter() - send_started,
            )
            completed = True
    except BilibiliCookieError as exc:
        log.warning("B 站 Cookie 不可用 bvid_url=%s error=%s", url_text, exc)
        _send_error(reply, group_id, str(exc))
    except (BilibiliError, requests.RequestException) as exc:
        log.warning("B 站视频解析失败 bvid_url=%s error=%s", url_text, exc)
        _send_error(reply, group_id, str(exc))
    except Exception:
        log.exception("B 站视频解析发生未预期异常 bvid_url=%s", url_text)
        _send_error(reply, group_id, "发生未预期异常，请查看日志")
    finally:
        if video_file is not None:
            try:
                video_file.unlink(missing_ok=True)
            except OSError:
                log.warning("清理 B 站临时视频失败 path=%s", video_file, exc_info=True)
        log.info(
            "bilibili_stage=handle_done success=%s elapsed=%.3fs",
            completed,
            time.perf_counter() - started,
        )


def _resolve_video_url(
    text: str,
    *,
    session: requests.Session | None = None,
) -> str:
    url_type = is_bilibili_url(text)
    log.info("bilibili_stage=url_resolve_start url_type=%s", url_type)
    if url_type == 1:
        return get_long_url(text, session=session)
    if url_type == 2:
        return get_bilibili_url(text)
    return ""


def _send_video_result(
    reply: Reply,
    group_id: str,
    self_id: str,
    *,
    video: BilibiliVideo,
    video_url: str,
    media_message: tuple[str, Any],
) -> None:
    info = video.info
    all_msgs: list[tuple[str, Any]] = [
        (Type.Msg.at, self_id),
        (Type.Msg.text, _format_video_info(video, video_url)),
    ]

    video_pic = _normalize_bilibili_asset_url(info.get("pic"))
    if video_pic:
        all_msgs.extend(
            [
                (Type.Msg.at, self_id),
                (Type.Msg.image, video_pic),
            ]
        )
    all_msgs.extend(
        [
            (Type.Msg.at, self_id),
            media_message,
        ]
    )

    forward_nodes: list[dict[str, Any]] = []
    reply.set_message(all_msgs, forward_nodes)
    reply.send_group_msg(group_id=group_id, messages=[(Type.Msg.node, forward_nodes)])


def _format_video_info(video: BilibiliVideo, video_url: str) -> str:
    info = video.info
    owner = info.get("owner") if isinstance(info.get("owner"), dict) else {}
    stat = info.get("stat") if isinstance(info.get("stat"), dict) else {}
    pubdate = _format_timestamp(info.get("pubdate"))
    page_number = video.page.get("page")
    page_title = str(video.page.get("part") or "")
    page_line = ""
    if int(info.get("videos") or 1) > 1:
        page_line = f"分P：P{page_number} {page_title}\n\n"
    return (
        f"标题：{info.get('title') or ''}\n\n"
        f"{page_line}"
        f"简介：\n{info.get('desc') or ''}\n\n"
        f"发布时间：{pubdate}\n\n"
        f"视频作者：{owner.get('name') or ''}\n\n"
        f"视频播放数：{stat.get('view') or 0}\n\n"
        f"点赞：{stat.get('like') or 0}  收藏：{stat.get('favorite') or 0}\n"
        f"投币：{stat.get('coin') or 0}  转发：{stat.get('share') or 0}\n\n"
        f"清晰度：{video.stream.quality_description}\n"
        f"视频大小：{format_file_size(video.stream.size_bytes)}\n\n"
        f"视频链接：{video_url}\n"
    )


def _format_timestamp(value: Any) -> str:
    try:
        return datetime.fromtimestamp(int(value)).strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError, OSError, OverflowError):
        return "未知"


def _normalize_bilibili_asset_url(value: Any) -> str:
    url = str(value or "").strip()
    if url.startswith("//"):
        return f"https:{url}"
    if url.startswith("http://"):
        return f"https://{url.removeprefix('http://')}"
    return url


def _send_error(reply: Reply, group_id: str, detail: str) -> None:
    try:
        reply.send_group_msg(
            group_id=group_id,
            messages=[(Type.Msg.text, f"B 站视频解析失败：{detail}")],
        )
    except CaptExceptions as exc:
        log.warning("B 站视频解析失败提示未投递 group_id=%s error_code=%s", group_id, exc.ep_code)


def register(context: PluginContext) -> None:
    def handle(msg: Message) -> None:
        if msg.message_len == 1 and msg.messages[0]["type"] == Type.Msg.text:
            submit_video(context, msg, str(msg.messages[0]["data"].get("text") or ""))

    context.command(
        context.CmdType.re,
        handle,
        is_bilibili_url,
        context.Permission.users,
        feature="bilibili_video",
        display_name="B 站链接解析",
        description="按 8K、4K、1080P60、1080P 等顺序获取；最大 200 MB。",
    )
