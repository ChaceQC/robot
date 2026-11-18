from __future__ import annotations

import re
import threading
import time
from dataclasses import replace
from typing import Any
from uuid import uuid4

from robot_core.foundation.types import Type
from robot_core.observability import logger
from robot_napcat.message import Message
from robot_napcat.message_parts.reply_resolution import (
    REPLY_RESOLUTION_ERROR_KEY,
    RESOLVED_REPLY_MESSAGE_KEY,
)
from plugins.ai_talk.messaging.images import ImageStore
from plugins.ai_talk.messaging.inputs import MessageSource
from plugins.ai_talk.messaging.sending import MessageSender, ReplyTarget
from plugins.ai_talk.settings.runtime import read_settings
from plugins.gpt_image.services.generation import GenerationError, GenerationService, WORKER_TOKEN
from plugins.gpt_image.services.gif_images import cleanup_gifs
from plugins.gpt_image.services.image_inputs import ImageInputError, MAX_EDIT_INPUTS, MAX_SOURCE_IMAGE_BYTES


def _message_text(msg: Message) -> str:
    return "".join(
        str(segment.get("data", {}).get("text", ""))
        for segment in msg.messages
        if isinstance(segment, dict)
        and segment.get("type") == Type.Msg.text
        and isinstance(segment.get("data"), dict)
    )


def _replied_image_segments(msg: Message) -> list[dict[str, Any]] | None:
    """Return every image in the quoted message; None means this is not a reply."""
    reply_segments = [
        segment
        for segment in msg.messages
        if isinstance(segment, dict) and segment.get("type") == Type.Msg.reply
    ]
    if not reply_segments:
        return None
    if len(reply_segments) != 1:
        raise ImageInputError("请只回复一条包含图片的消息后使用 #gpt 或 #gptgif。")

    reply_data = reply_segments[0].get("data")
    if not isinstance(reply_data, dict):
        raise ImageInputError("没有读取到被回复的原消息，请重新回复图片后使用 #gpt 或 #gptgif。")
    source_event = reply_data.get(RESOLVED_REPLY_MESSAGE_KEY)
    if not isinstance(source_event, dict):
        if reply_data.get(REPLY_RESOLUTION_ERROR_KEY):
            raise ImageInputError("读取被回复消息失败，请重新回复图片后使用 #gpt 或 #gptgif。")
        raise ImageInputError("没有读取到被回复的原消息，请重新回复图片后使用 #gpt 或 #gptgif。")

    source_message = source_event.get("message")
    if not isinstance(source_message, list):
        raise ImageInputError("被回复的原消息内容不可读取。")
    images = [
        segment
        for segment in source_message
        if isinstance(segment, dict) and segment.get("type") == Type.Msg.image
    ]
    return images


class ImageCommandController:
    def __init__(self, context: Any, *, image_store: ImageStore | None = None) -> None:
        self.context = context
        self.storage = context.storage
        self.runs = self.storage.repositories.ai_run
        self.images = image_store or ImageStore(self.storage, context.reply)
        self.sender = MessageSender(context.reply)
        self.generation = GenerationService(self.storage, self.images)

    def _notice(self, target: ReplyTarget, text: str) -> None:
        try:
            self.sender.send_text(target, text, at_sender=target.is_group)
        except Exception as exc:
            logger.logger.warning("GPT Image 提示未投递 error_type=%s", type(exc).__name__)

    def handle(self, msg: Message) -> threading.Thread | None:
        match = re.fullmatch(r"\s*#(gptgif|gpt)(?:\s+(.*))?\s*", _message_text(msg), flags=re.IGNORECASE | re.DOTALL)
        if not match:
            return None
        command = "#" + match.group(1).lower()
        output_format = "gif" if command == "#gptgif" else "png"
        prompt = (match.group(2) or "").strip()
        target = ReplyTarget.from_message(msg)
        if not prompt:
            self._notice(target, f"用法：{command} 提示词；附带或回复一张或多张静态图片可编辑；{command} 重发 可重发已保存结果。")
            return None
        if not msg.user_id:
            self._notice(target, "无法识别你的用户 ID，暂时不能使用生图。")
            return None
        resend = prompt in {"重发", "重发图片"}
        for prefix in ("重新生成 ", "再生成 "):
            if prompt.startswith(prefix):
                prompt = prompt[len(prefix):].strip()
                break
        if prompt in {"重新生成", "再生成"} or not prompt:
            self._notice(target, f"请在 {command} 重新生成 后附上完整提示词；需要编辑时同时附带或引用源图片。")
            return None
        source = MessageSource.from_message(msg)
        source_images = None
        try:
            if not resend:
                attached_images = [
                    part for part in msg.messages
                    if isinstance(part, dict) and part.get("type") == Type.Msg.image
                ]
                replies = [
                    part for part in msg.messages
                    if isinstance(part, dict) and part.get("type") == Type.Msg.reply
                ]
                reply_data = replies[0].get("data") if len(replies) == 1 else None
                published = self.runs.find_reply(source.record(), str(reply_data.get("id", ""))) if isinstance(reply_data, dict) else None
                published_ids = published["checkpoint"].get("result_images", []) if published else []
                quoted_images = (
                    [{"published_image_id": image_id} for image_id in published_ids]
                    if published_ids else _replied_image_segments(msg)
                )
                source_images = [
                    (segment, str(reply_data.get("id", "")), index)
                    for index, segment in enumerate(quoted_images or [])
                ] + [
                    (segment, source.message_id, index)
                    for index, segment in enumerate(attached_images)
                ]
                if len(source_images) > MAX_EDIT_INPUTS:
                    raise ImageInputError(f"一次最多编辑 {MAX_EDIT_INPUTS} 张图片；共收到 {len(source_images)} 张。")
                if quoted_images is not None and not source_images:
                    raise ImageInputError("你回复的原消息里没有图片。")
                for image_id in published_ids:
                    image = self.images.repository.get(image_id, published["user_id"])
                    if image is not None and image["media_type"] == "image/gif":
                        raise ImageInputError("GIF 不支持作为编辑输入，请使用 PNG、JPEG 或 WebP 静态图片。")
        except ImageInputError as exc:
            self._notice(target, str(exc))
            return None
        settings = replace(
            read_settings(self.storage), max_images=MAX_EDIT_INPUTS, max_image_bytes=MAX_SOURCE_IMAGE_BYTES,
        )
        run_id = uuid4().hex
        if not self.runs.create(
            run_id, source.event_key, target.user_id, "gpt_image", source.record(),
            settings.record_retention_days * 86400,
        ):
            return None
        self.runs.update(run_id, checkpoint={"kind": "image_command", "worker_token": WORKER_TOKEN})
        worker = threading.Thread(
            target=self._run, args=(target, source, run_id, prompt, source_images, settings, resend, output_format),
            name=f"gpt-image-{run_id[:8]}", daemon=True,
        )
        try:
            worker.start()
        except Exception:
            self.runs.update(run_id, status="failed", send_status="skipped", error_code="worker_unavailable")
            raise
        return worker

    def _run(self, target, source, run_id, prompt, source_images, settings, resend, output_format) -> None:
        try:
            if resend:
                operation_ids = self.generation.prepare_resend(target.user_id, run_id)
                caption = "重发已保存的图片，本次不再扣生图次数。"
            else:
                try:
                    self.images.cleanup(settings)
                    cleanup_gifs(self.images, settings)
                except Exception as exc:
                    logger.logger.warning("GPT Image 缓存清理未完成 error_type=%s", type(exc).__name__)
                subject = "GIF 动图" if output_format == "gif" else "图片"
                self._notice(target, f"正在{'编辑' if source_images else '生成'}{' ' if output_format == 'gif' else ''}{subject}，请稍候。")
                deadline = time.monotonic() + settings.image_generation_timeout_seconds
                cancelled = threading.Event()
                image_ids = []
                if source_images:
                    for segment, message_id, index in source_images:
                        origin = {**source.record(), "message_id": message_id, "generated_index": index}
                        check = lambda: self.generation._check(cancelled, deadline)
                        image_ids.append(self.images.import_published(
                            segment["published_image_id"], target.user_id, origin, run_id, settings, check,
                        ) if segment.get("published_image_id") else self.images.capture(
                            target.user_id, segment, origin, run_id, settings, check,
                        ))
                result = self.generation.generate(
                    prompt=prompt, image_ids=tuple(image_ids), user_id=target.user_id, run_id=run_id,
                    request_key=run_id, settings=settings, cancel_event=cancelled, deadline=deadline,
                    regenerate=True, output_format=output_format, size="auto",
                )
                operation_ids = [result.operation_id]
                caption = "图片已生成。"
                self.runs.update(run_id, status="completed", result=caption, send_status="pending", checkpoint={
                    "kind": "image_command", "worker_token": WORKER_TOKEN,
                    "result_images": list(result.image_ids), "image_operations": operation_ids,
                })
            self.generation.deliver(
                operation_ids=operation_ids, user_id=target.user_id, run_id=run_id, target=target,
                sender=self.sender, text=caption, settings=settings, explicit=resend,
            )
        except Exception as exc:
            record = self.runs.get(run_id)
            if record and record["send_status"] == "sent":
                logger.logger.warning("GPT Image 已投递，附加记录未完成 error_type=%s", type(exc).__name__)
                return
            if record and record["status"] == "completed":
                if record["send_status"] == "pending":
                    self.runs.record_delivery(run_id, {"status": "failed"}, error_code="delivery_failed")
                text = str(exc) if isinstance(exc, (GenerationError, ImageInputError)) else "图片已保存，但投递失败或状态未知；使用 #gpt 重发 可复用结果，不会再次生成或扣次。"
            else:
                code = exc.code if isinstance(exc, GenerationError) else "image_input_error" if isinstance(exc, ImageInputError) else "image_error"
                self.runs.update(run_id, status="interrupted" if code == "generation_unknown" else "failed", send_status="skipped", error_code=code)
                text = str(exc) if isinstance(exc, (GenerationError, ImageInputError)) else "图片请求未完成，请稍后再试。"
            self._notice(target, text)
            logger.logger.warning("GPT Image 请求收尾 error_type=%s", type(exc).__name__)


def handle(msg: Message, context: Any) -> threading.Thread | None:
    return ImageCommandController(context).handle(msg)


def register(context: Any) -> None:
    controller = ImageCommandController(context)
    context.command(context.CmdType.text, controller.handle, "#gpt", context.Permission.users)
