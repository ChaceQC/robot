from __future__ import annotations

import threading
import time
from typing import Any

from robot_core.foundation.bounded_io import bounded_call
from robot_core.observability import logger

from .delivery import send_and_record
from .generation import IMAGE_RESULT_MISSING, WORKER_TOKEN, GenerationError
from .images import ImageStore
from .sending import DeliveryError, MessageSender, ReplyTarget


_REFUSALS = {
    "image_result_missing": IMAGE_RESULT_MISSING,
    "image_delivery_busy": "图片正在发送，请等待投递结果。",
    "image_delivery_unknown": "上次图片投递状态未知，没有自动重发；确认需要时使用 #gpt 重发 或 #ds 重发图片。",
    "delivery_already_started": "本次投递已处理或已停止，没有重复发送。",
}


def deliver_images(
    storage: Any, images: ImageStore, *, operation_ids: list[str], run_id: str, target: ReplyTarget,
    sender: MessageSender, text: str, settings: Any, source_name: str = "", explicit: bool = False,
    cancel_event: threading.Event | None = None,
) -> str:
    """投递已保存的结果；即使调用方已停止等待，发送线程也会保存真实回执。"""
    user_id = target.user_id
    runs, operations = storage.repositories.ai_run, storage.repositories.image_operation
    operation_ids = list(dict.fromkeys(operation_ids))
    timeout = settings.delivery_timeout_seconds
    preparation_cancelled = threading.Event()

    def check_cancelled() -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("图片投递已停止")
        if preparation_cancelled.is_set():
            raise TimeoutError("图片发送准备已超时")

    def deliver() -> str:
        records = [operations.get(operation_id, user_id) for operation_id in operation_ids]
        if not records or any(record is None or record["status"] != "completed" for record in records):
            raise GenerationError("image_result_missing", IMAGE_RESULT_MISSING)
        image_ids = list(dict.fromkeys(image_id for record in records for image_id in record["image_ids"]))
        resolved = []
        for image_id in image_ids:
            image = images.repository.get(image_id, user_id)
            if image is not None and image["media_type"] == "image/gif":
                from .gif_images import resolve_gif

                resolved.append(resolve_gif(images, image, user_id, run_id, settings, check_cancelled))
            else:
                resolved.append(images.resolve(image_id, user_id, run_id, settings, check_cancelled))
        check_cancelled()
        delivery = {"status": "sending", "attempts": 1, "started_at": time.time(), "worker_token": WORKER_TOKEN}
        refusal = operations.begin_delivery(operation_ids, user_id, run_id, delivery, explicit=explicit)
        if refusal:
            raise GenerationError(refusal, _REFUSALS[refusal])

        def record(receipt: dict[str, Any]) -> None:
            runs.record_delivery(run_id, receipt, error_code=receipt["error_code"])
            operations.record_delivery(operation_ids, user_id, run_id, receipt)

        message_id = send_and_record(
            lambda: sender.send_images(target, text, resolved, source_name, timeout=timeout), record, delivery,
        )
        try:
            images.associate_sent(image_ids, user_id, runs.get(run_id)["source"], message_id)
        except Exception as exc:
            logger.logger.warning("图片来源关联暂未更新 error_type=%s", type(exc).__name__)
        return message_id

    try:
        if cancel_event is None:
            return deliver()
        return bounded_call(
            deliver, cancel_event=cancel_event, deadline=time.monotonic() + timeout,
            operation_event=preparation_cancelled,
        )
    except DeliveryError:
        raise
    except Exception as exc:
        cancelled = isinstance(exc, InterruptedError)
        code = "cancelled" if cancelled else exc.code if isinstance(exc, GenerationError) else "delivery_preparation_failed"
        if runs.finish_pending_delivery(run_id, "skipped" if cancelled else "failed", code) or isinstance(exc, GenerationError):
            raise
        runs.mark_delivery_unknown(run_id)
        operations.mark_delivery_unknown(operation_ids, user_id, run_id)
        if cancelled:
            raise
        current = runs.get(run_id)
        if current["send_status"] == "sent":
            return current["reply_ids"][0]
        if current["send_status"] == "unknown":
            raise DeliveryError("unknown", "未能确认投递状态") from None
        raise
