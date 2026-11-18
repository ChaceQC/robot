from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import requests

from plugins.media.douyin.client import (
    DouyinClient,
    DouyinError,
    DouyinFileTooLarge,
    DouyinImagePost,
    DouyinUnsupportedError,
    DouyinVideo,
    format_file_size,
)
from plugins.media.shared.mp4_info import describe_mp4_quality
from plugins.media.shared.video_utils import (
    get_dy_url,
    is_dy_url,
    should_send_video_as_file,
)
from robot_core.foundation.types import Type
from robot_core.observability.logger import get_logger
from robot_core.persistence.storage import get_storage
from robot_napcat.api.utils import reply
from robot_napcat.message import Message


storage = get_storage()
log = get_logger("plugin.media.douyin")


def handle(msg: Message) -> None:
    if not msg.is_group:
        return
    if msg.group_id not in storage.feature_items("bilibili_group"):
        return
    if msg.message_len != 1 or msg.messages[0]["type"] != Type.Msg.text:
        return

    url_text = str(msg.messages[0]["data"].get("text") or "")
    if not get_dy_url(url_text):
        return

    video_file: Path | None = None
    try:
        with DouyinClient() as client:
            video = client.get_video(url_text)
            if isinstance(video, DouyinImagePost):
                _send_image_result(msg, post=video)
                return
            quality_label = video.stream.quality_label
            try:
                video_file = client.download_video(video).resolve(strict=True)
                quality_label = describe_mp4_quality(video_file) or quality_label
                media_message = (
                    Type.Msg.file
                    if should_send_video_as_file(video_file)
                    else Type.Msg.video,
                    str(video_file),
                )
            except DouyinFileTooLarge as exc:
                media_message = (Type.Msg.text, f"视频过大，未发送：{exc}")

            _send_video_result(
                msg,
                video=video,
                media_message=media_message,
                quality_label=quality_label,
            )
    except DouyinUnsupportedError as exc:
        log.info("抖音作品暂不支持 url=%s error=%s", url_text, exc)
        _send_error(msg, str(exc))
    except (DouyinError, requests.RequestException) as exc:
        log.warning("抖音作品解析失败 url=%s error=%s", url_text, exc)
        _send_error(msg, str(exc))
    except Exception:
        log.exception("抖音作品解析发生未预期异常 url=%s", url_text)
        _send_error(msg, "发生未预期异常，请查看日志")
    finally:
        if video_file is not None:
            try:
                video_file.unlink(missing_ok=True)
            except OSError:
                log.warning("清理抖音临时视频失败 path=%s", video_file, exc_info=True)


def _send_image_result(msg: Message, *, post: DouyinImagePost) -> None:
    item = post.item
    author = item.get("author") if isinstance(item.get("author"), dict) else {}
    info = (
        f"简介：\n{item.get('desc') or ''}\n\n"
        f"发布时间：{_format_timestamp(item.get('create_time'))}\n"
        f"作品作者：{author.get('nickname') or ''}\n"
        f"图片数量：{len(post.image_urls)}\n\n"
        f"作品链接：{post.original_url}\n"
    )
    all_msgs: list[tuple[str, Any]] = [
        (Type.Msg.at, msg.self_id),
        (Type.Msg.text, info),
    ]
    for url in post.image_urls:
        all_msgs.extend([(Type.Msg.at, msg.self_id), (Type.Msg.image, url)])
    forward_nodes: list[dict[str, Any]] = []
    reply.set_message(all_msgs, forward_nodes)
    reply.send_group_msg(
        group_id=msg.group_id,
        messages=[(Type.Msg.node, forward_nodes)],
    )


def _send_video_result(
    msg: Message,
    *,
    video: DouyinVideo,
    media_message: tuple[str, Any],
    quality_label: str,
) -> None:
    all_msgs: list[tuple[str, Any]] = [
        (Type.Msg.at, msg.self_id),
        (Type.Msg.text, _format_video_info(video, quality_label=quality_label)),
    ]
    if video.cover_url:
        all_msgs.extend(
            [
                (Type.Msg.at, msg.self_id),
                (Type.Msg.image, video.cover_url),
            ]
        )
    all_msgs.extend(
        [
            (Type.Msg.at, msg.self_id),
            media_message,
        ]
    )

    forward_nodes: list[dict[str, Any]] = []
    reply.set_message(all_msgs, forward_nodes)
    reply.send_group_msg(
        group_id=msg.group_id,
        messages=[(Type.Msg.node, forward_nodes)],
    )


def _format_video_info(video: DouyinVideo, *, quality_label: str) -> str:
    item = video.item
    author = item.get("author") if isinstance(item.get("author"), dict) else {}
    statistics = (
        item.get("statistics") if isinstance(item.get("statistics"), dict) else {}
    )
    publish_time = _format_timestamp(item.get("create_time"))
    duration = _format_duration(
        (item.get("video") or {}).get("duration")
        if isinstance(item.get("video"), dict)
        else None
    )

    return (
        f"简介：\n{item.get('desc') or ''}\n\n"
        f"发布时间：{publish_time}\n"
        f"视频时长：{duration}\n\n"
        f"视频作者：{author.get('nickname') or ''}\n\n"
        f"点赞：{statistics.get('digg_count') or 0}  "
        f"评论：{statistics.get('comment_count') or 0}\n"
        f"收藏：{statistics.get('collect_count') or 0}  "
        f"转发：{statistics.get('share_count') or 0}\n\n"
        f"清晰度：{quality_label}\n"
        f"视频大小：{format_file_size(video.stream.size_bytes)}\n\n"
        f"视频链接：{video.original_url}\n"
    )


def _format_timestamp(value: Any) -> str:
    try:
        return datetime.fromtimestamp(int(value)).strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError, OSError, OverflowError):
        return "未知"


def _format_duration(value: Any) -> str:
    try:
        total_seconds = max(0, int(value) // 1000)
    except (TypeError, ValueError):
        return "未知"
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def _send_error(msg: Message, detail: str) -> None:
    reply.send_group_msg(
        group_id=msg.group_id,
        messages=[(Type.Msg.text, f"抖音作品解析失败：{detail}")],
    )


def register(context):
    context.command(
        context.CmdType.re,
        handle,
        is_dy_url,
        context.Permission.users,
        feature="douyin_video",
        display_name="抖音链接解析",
        description="无需登录态解析抖音视频和图文；视频超过 100 MB 按文件发送，最大 200 MB。",
    )
