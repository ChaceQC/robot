from __future__ import annotations

import threading
import time
from typing import Any, Callable

from plugins._shared.ai_media.sending import DeliveryError, MessageSender, ReplyTarget
from robot_core.foundation.bounded_io import bounded_call
from robot_core.observability import logger
from robot_core.persistence.repositories.ai_runtime import AiRunRepository


def send_and_record(
    send: Callable[[], str], record: Callable[[dict[str, Any]], None], delivery: dict[str, Any],
) -> str:
    """发送已领取的投递，并在取得实际结果的线程中保存回执。"""
    try:
        message_id = send()
    except Exception as exc:
        status = exc.status if isinstance(exc, DeliveryError) else "unknown"
        record({
            **delivery, "status": status, "completed_at": time.time(), "error_code": "delivery_" + status,
        })
        if isinstance(exc, DeliveryError):
            raise
        raise DeliveryError(status, "未能确认投递状态") from None
    record({
        **delivery, "status": "sent", "message_ids": [message_id], "completed_at": time.time(), "error_code": "",
    })
    return message_id


def deliver_answer(
    runs: AiRunRepository, sender: MessageSender, target: ReplyTarget, run_id: str, text: str,
    source_name: str, *, cancel_event: threading.Event, timeout: float,
) -> str:
    def deliver() -> str:
        delivery = {"status": "sending", "attempts": 1, "started_at": time.time()}
        if not runs.begin_delivery(run_id, delivery):
            return "skipped"
        send_and_record(
            lambda: sender.send_answer(target, text, source_name, timeout=timeout),
            lambda receipt: runs.record_delivery(run_id, receipt, error_code=receipt["error_code"]),
            delivery,
        )
        return "sent"

    try:
        return bounded_call(deliver, cancel_event=cancel_event, deadline=time.monotonic() + timeout)
    except Exception as exc:
        if isinstance(exc, DeliveryError):
            status = exc.status
        else:
            cancelled = isinstance(exc, InterruptedError)
            status = "skipped" if cancelled else "failed"
            code = "cancelled" if cancelled else "delivery_preparation_failed"
            if not runs.finish_pending_delivery(run_id, status, code):
                runs.mark_delivery_unknown(run_id)
                record = runs.get(run_id)
                status = record["send_status"] if record else "skipped"
        if status != "sent":
            logger.logger.warning("AI 最终投递未完成 status=%s error_type=%s", status, type(exc).__name__)
        return status
