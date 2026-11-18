from __future__ import annotations

import base64
import hashlib
import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Callable
from uuid import uuid4

from robot_core.observability import logger
from plugins.gpt_image import config as image_config
from plugins.gpt_image.services.image_inputs import ImageInputError, image_extension, read_image_bytes


WORKER_TOKEN = uuid4().hex


def generate_images(**kwargs: Any) -> list[str]:
    # 未启用生图时不提前导入上游生成依赖。
    from plugins.gpt_image.services.image_generator import generate_images as request_images

    return request_images(**kwargs)


class GenerationError(RuntimeError):
    def __init__(self, code: str, message: str, *, operation_id: str = "") -> None:
        self.code = code
        self.operation_id = operation_id
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class GeneratedImages:
    operation_id: str
    image_ids: tuple[str, ...]
    reused: bool = False


_MESSAGES = {
    "image_busy": "你的上一张图片仍在生成，请等待结果；停止对话不会重复启动尚未结束的生图请求。",
    "image_capacity": "当前生图请求较多，请稍后再试；本次没有调用生图服务。",
    "image_quota": "你的生图次数已达上限；已有结果仍可重发，不再扣次。",
    "generation_unknown": "上游生成结果未知，没有自动重试。请先等待；确认需要重新生成时再明确提出。",
    "image_result_missing": "没有可用的已生成图片，请先生成图片。",
    "image_delivery_busy": "图片正在发送，请等待投递结果。",
    "image_delivery_unknown": "上次图片投递状态未知，没有自动重发；确认需要时使用 #gpt 重发 或 #ds 重发图片。",
    "delivery_already_started": "本次投递已处理或已停止，没有重复发送。",
}


class GenerationService:
    def __init__(self, storage: Any, images: Any) -> None:
        self.storage, self.images = storage, images
        self.operations = storage.repositories.image_operation
        self.runs = storage.repositories.ai_run
        self.operations.recover(WORKER_TOKEN)

    @staticmethod
    def _check(cancel_event: threading.Event, deadline: float) -> None:
        if cancel_event.is_set():
            raise InterruptedError("图片请求已停止")
        if time.monotonic() >= deadline:
            raise TimeoutError("图片请求达到时限")

    def generate(
        self, *, prompt: str, image_ids: tuple[str, ...], user_id: str, run_id: str,
        request_key: str, settings: Any, cancel_event: threading.Event, deadline: float,
        regenerate: bool = False, output_format: str = "png", size: str = "1024x1024",
    ) -> GeneratedImages:
        self._check(cancel_event, deadline)
        if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 8000:
            raise GenerationError("invalid_image_prompt", "图片提示词须为 1–8000 字符。")
        if len(image_ids) > settings.max_images:
            raise GenerationError("image_limit", f"本次最多使用 {settings.max_images} 张源图片。")
        base_url, api_key, model, limit = image_config.get_settings()
        if not base_url or not api_key:
            raise GenerationError("image_unconfigured", "生图尚未配置：请设置 GPT_IMAGE_BASE_URL 和 GPT_IMAGE_API_KEY。")
        if not model.startswith("gpt-image-"):
            raise GenerationError("image_model_invalid", "GPT_IMAGE_MODEL 必须是 GPT Image 型号。")
        checksums = []
        for image_id in image_ids:
            record = self.images.repository.get(image_id, user_id)
            if record is None:
                raise GenerationError("image_access_denied", "源图片不属于当前 QQ 号，请明确引用或重新提供图片。")
            checksums.append(record["checksum"])
        signature_parts = [
            "image-request-v1", prompt.strip(), checksums, model,
            hashlib.sha256(base_url.rstrip("/").encode("utf-8")).hexdigest(),
            size, "high", output_format, 1,
        ]
        if output_format == "gif":
            signature_parts.extend((60, 2000 / 60))
        signature = hashlib.sha256(json.dumps(
            signature_parts, ensure_ascii=False, separators=(",", ":"),
        ).encode("utf-8")).hexdigest()
        record, reservation = self.operations.reserve(
            user_id=user_id, request_key=request_key, signature=signature, run_id=run_id,
            input_ids=list(image_ids), worker_token=WORKER_TOKEN, limit=limit,
            capacity=settings.max_active_image_generations,
            retention_seconds=settings.record_retention_days * 86400, regenerate=regenerate,
        )
        if record is None:
            raise GenerationError(reservation, _MESSAGES[reservation])
        operation_id = record["operation_id"]
        if reservation == "reused":
            status = record["status"]
            if status == "completed":
                for image_id in record["image_ids"]:
                    image = self.images.repository.get(image_id, user_id)
                    if image is not None and image["media_type"] == "image/gif":
                        from plugins.gpt_image.services.gif_images import resolve_gif

                        resolve_gif(self.images, image, user_id, run_id, settings, lambda: self._check(cancel_event, deadline))
                    else:
                        self.images.load_bytes(image_id, user_id, run_id, settings, lambda: self._check(cancel_event, deadline))
                return GeneratedImages(operation_id, tuple(record["image_ids"]), True)
            code = "image_busy" if status in {"preparing", "running"} else "generation_unknown" if status == "unknown" else "generation_failed"
            raise GenerationError(code, _MESSAGES.get(code, "本次生成已失败，没有自动重放操作。"), operation_id=operation_id)
        started = False
        upstream_returned = False
        try:
            with TemporaryDirectory(prefix="robot-gpt-image-") as directory:
                paths = []
                for index, image_id in enumerate(image_ids):
                    _, content = self.images.load_bytes(
                        image_id, user_id, run_id, settings, lambda: self._check(cancel_event, deadline),
                    )
                    path = Path(directory) / f"input-{index + 1}{image_extension(content)}"
                    path.write_bytes(content)
                    paths.append(path)
                self._check(cancel_event, deadline)
                if not self.operations.start(operation_id, user_id):
                    raise GenerationError("generation_interrupted", "图片操作已结束，没有重复调用上游。")
                started = True
                encoded = generate_images(
                    prompt=prompt.strip(), base_url=base_url, api_key=api_key, model=model,
                    input_images=paths, size=size, output_format=output_format,
                    timeout_seconds=max(0.1, min(
                        settings.image_generation_timeout_seconds, deadline - time.monotonic(),
                    )),
                )
                upstream_returned = True
            if not encoded or len(encoded) > settings.max_images:
                raise ValueError("无效的生成结果数量")
            # 同步上游可能在停止/本地超时后才返回；真实结果仍先保存并至多计次一次。
            # 这里不写对话历史、不发消息，也不因取消而丢弃已付费的图片。
            source = {**self.runs.get(run_id)["source"], "message_id": "", "kind": "generated", "operation_id": operation_id}
            outputs = []
            for value in encoded:
                if output_format == "gif":
                    content = base64.b64decode(value)
                    if content.startswith((b"GIF87a", b"GIF89a")):
                        from plugins.gpt_image.services.gif_images import capture_gif

                        outputs.append(capture_gif(self.images, user_id, content, source, run_id, settings, lambda: None))
                    else:
                        outputs.append(self.images.capture_bytes(user_id, content, source, run_id, settings, lambda: None))
                else:
                    content = read_image_bytes(self.images.reply, {"type": "image", "data": {"file": "base64://" + value}}, max_bytes=settings.max_image_bytes)
                    outputs.append(self.images.capture_bytes(user_id, content, source, run_id, settings, lambda: None))
            saved = self.operations.complete(operation_id, user_id, outputs)
            return GeneratedImages(operation_id, tuple(saved["image_ids"]))
        except Exception as exc:
            status_code = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
            logger.logger.warning(
                "图片生成未完成 stage=%s error_type=%s status_code=%s",
                "postprocess" if upstream_returned else "upstream" if started else "preparing",
                type(exc).__name__, status_code if type(status_code) is int and 100 <= status_code <= 599 else None,
            )
            rejected = status_code in {400, 401, 403, 404, 413, 415, 422, 429}
            unknown = started and not rejected
            code = "generation_unknown" if unknown else "generation_cancelled" if isinstance(exc, InterruptedError) else "image_input_error" if isinstance(exc, ImageInputError) else "generation_failed"
            self.operations.fail(operation_id, user_id, code, unknown=unknown)
            if isinstance(exc, InterruptedError):
                raise
            if upstream_returned:
                message = "上游已返回结果，但本地图片处理、保存或计次失败，没有自动重试。"
                if isinstance(exc, ImageInputError):
                    message += str(exc)
            else:
                message = _MESSAGES[code] if unknown else str(exc) if isinstance(exc, ImageInputError) else "图片生成未完成，本次没有计入成功生图次数。"
            raise GenerationError(code, message, operation_id=operation_id) from None

    def results(self, operation_ids: list[str], user_id: str) -> list[dict[str, Any]]:
        records = [self.operations.get(operation_id, user_id) for operation_id in dict.fromkeys(operation_ids)]
        if not records or any(record is None or record["status"] != "completed" for record in records):
            raise GenerationError("image_result_missing", _MESSAGES["image_result_missing"])
        return records

    def record_delivery(self, operation_ids: list[str], user_id: str, run_id: str, delivery: dict[str, Any]) -> None:
        self.runs.record_delivery(run_id, delivery, error_code=delivery.get("error_code", ""))
        self.operations.record_delivery(operation_ids, user_id, run_id, delivery)

    def deliver(
        self, *, operation_ids: list[str], user_id: str, run_id: str, target: Any,
        sender: Any, text: str, settings: Any, source_name: str = "", explicit: bool = False,
        check_cancelled: Callable[[], None] = lambda: None,
    ) -> str:
        from plugins.ai_talk.messaging.sending import DeliveryError

        records = self.results(operation_ids, user_id)
        image_ids = list(dict.fromkeys(image_id for record in records for image_id in record["image_ids"]))
        images = []
        for image_id in image_ids:
            image = self.images.repository.get(image_id, user_id)
            if image is not None and image["media_type"] == "image/gif":
                from plugins.gpt_image.services.gif_images import resolve_gif

                images.append(resolve_gif(self.images, image, user_id, run_id, settings, check_cancelled))
            else:
                images.append(self.images.resolve(image_id, user_id, run_id, settings, check_cancelled))
        check_cancelled()
        delivery = {"status": "sending", "attempts": 1, "started_at": time.time(), "worker_token": WORKER_TOKEN}
        refusal = self.operations.begin_delivery(operation_ids, user_id, run_id, delivery, explicit=explicit)
        if refusal:
            raise GenerationError(refusal, _MESSAGES[refusal])
        try:
            message_id = sender.send_images(target, text, images, source_name, timeout=settings.delivery_timeout_seconds)
        except Exception as exc:
            status = exc.status if isinstance(exc, DeliveryError) else "unknown"
            self.record_delivery(operation_ids, user_id, run_id, {
                **delivery, "status": status, "completed_at": time.time(), "error_code": "delivery_" + status,
            })
            raise
        receipt = {**delivery, "status": "sent", "message_ids": [message_id], "completed_at": time.time()}
        self.record_delivery(operation_ids, user_id, run_id, receipt)
        try:
            self.images.associate_sent(image_ids, user_id, self.runs.get(run_id)["source"], message_id)
        except Exception as exc:
            logger.logger.warning("图片来源关联暂未更新 error_type=%s", type(exc).__name__)
        return message_id

    def prepare_resend(self, user_id: str, run_id: str) -> list[str]:
        records = self.operations.latest_batch(user_id)
        if not records:
            raise GenerationError("image_result_missing", _MESSAGES["image_result_missing"])
        operation_ids = [record["operation_id"] for record in records]
        image_ids = list(dict.fromkeys(image_id for record in records for image_id in record["image_ids"]))
        self.runs.update(run_id, status="completed", result="重发已保存的图片。", checkpoint={
            "kind": "image_resend", "result_images": image_ids, "image_operations": operation_ids,
        }, send_status="pending")
        return operation_ids
