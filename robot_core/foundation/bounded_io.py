from __future__ import annotations

import threading
import time
from typing import Any, Callable


# 同步 I/O 可能无法立即终止，总数有硬上限。模型/查询的迟到结果不能回写会话或触发新动作。
_operation_slots = threading.BoundedSemaphore(32)


class OperationCapacityError(RuntimeError):
    pass


def bounded_call(
    function: Callable[[], Any], *, cancel_event: threading.Event,
    deadline: float, operation_event: threading.Event | None = None,
) -> Any:
    if cancel_event.is_set():
        raise InterruptedError("本轮已停止")
    if time.monotonic() >= deadline:
        raise TimeoutError("执行超时")
    if not _operation_slots.acquire(blocking=False):
        raise OperationCapacityError("后台请求已达到上限")
    completed = threading.Event()
    result: list[Any] = []
    errors: list[BaseException] = []

    def work() -> None:
        try:
            if cancel_event.is_set() or (operation_event and operation_event.is_set()):
                raise InterruptedError("本轮已停止")
            if time.monotonic() >= deadline:
                raise TimeoutError("执行超时")
            result.append(function())
        except BaseException as exc:
            errors.append(exc)
        finally:
            _operation_slots.release()
            completed.set()

    try:
        threading.Thread(target=work, name="ai-bounded-io", daemon=True).start()
    except BaseException:
        _operation_slots.release()
        raise
    try:
        while True:
            if cancel_event.is_set():
                raise InterruptedError("本轮已停止")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("执行超时")
            if completed.wait(min(0.05, remaining)):
                if cancel_event.is_set():
                    raise InterruptedError("本轮已停止")
                if errors:
                    raise errors[0]
                return result[0]
    finally:
        if not completed.is_set() and operation_event is not None:
            operation_event.set()
