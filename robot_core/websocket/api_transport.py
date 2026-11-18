from __future__ import annotations

import concurrent.futures
import itertools
import threading
import uuid
from collections.abc import Callable
from typing import Any, Protocol

import msgspec

from robot_core.observability import logger
from robot_napcat.api.transport import NapCatApiTransportError, NapCatApiTransportUnavailable


log = logger.get_logger("bot")


class WebSocketSendPort(Protocol):
    @property
    def ready(self) -> bool:
        ...

    def in_event_loop_thread(self) -> bool:
        ...

    def thread_safe_send(
        self,
        data: dict[str, Any],
        *,
        on_error: Callable[[Exception], None] | None = None,
    ) -> bool:
        ...


class WebSocketApiTransport:
    """通过同一条 NapCat WebSocket 连接执行 API RPC。"""

    _decoder = msgspec.json.Decoder(type=dict[str, Any])

    def __init__(self, send_service: WebSocketSendPort) -> None:
        self.send_service = send_service
        self._echo_prefix = f"robot-rpc-{uuid.uuid4().hex}-"
        self._echo_counter = itertools.count(1)
        self._pending: dict[str, concurrent.futures.Future[dict[str, Any]]] = {}
        self._pending_lock = threading.RLock()

    @property
    def available(self) -> bool:
        # 在事件循环线程同步等待 Future 会阻塞 WebSocket 收包，因此该线程回退 HTTP。
        return self.send_service.ready and not self.send_service.in_event_loop_thread()

    @property
    def pending_count(self) -> int:
        with self._pending_lock:
            return len(self._pending)

    def request(
        self,
        action: str,
        params: dict[str, Any],
        *,
        timeout: int | float,
    ) -> dict[str, Any]:
        if not self.available:
            raise NapCatApiTransportUnavailable("NapCat WebSocket API 传输尚未就绪")

        future: concurrent.futures.Future[dict[str, Any]] = concurrent.futures.Future()
        with self._pending_lock:
            if not self.available:
                raise NapCatApiTransportUnavailable("NapCat WebSocket API 传输尚未就绪")
            echo = f"{self._echo_prefix}{next(self._echo_counter)}"
            self._pending[echo] = future

        request_data = {
            "action": action.lstrip("/"),
            "params": params,
            "echo": echo,
        }
        accepted = self.send_service.thread_safe_send(
            request_data,
            on_error=lambda exc: self._fail_one(echo, exc),
        )
        if not accepted:
            self._discard(echo, future)
            raise NapCatApiTransportUnavailable("NapCat WebSocket API 请求未进入发送队列")

        try:
            return future.result(timeout=max(0.001, float(timeout)))
        except concurrent.futures.TimeoutError as exc:
            self._discard(echo, future)
            raise NapCatApiTransportError(
                f"NapCat WebSocket API 请求超时: action={action} timeout={timeout}s"
            ) from exc
        finally:
            self._discard(echo, future)

    def resolve_raw(self, raw_message: str | bytes) -> bool:
        """匹配并完成 API Future；普通事件不做 JSON 解码。"""

        marker = self._echo_prefix if isinstance(raw_message, str) else self._echo_prefix.encode()
        if marker not in raw_message:
            return False
        try:
            response = self._decoder.decode(raw_message)
        except msgspec.DecodeError:
            return False

        echo = response.get("echo")
        if not isinstance(echo, str) or not echo.startswith(self._echo_prefix):
            return False

        with self._pending_lock:
            future = self._pending.pop(echo, None)
        if future is None:
            log.debug("忽略已超时或已取消的 WebSocket API 响应 echo=%s", echo)
            return True
        if not future.done():
            future.set_result(response)
        return True

    def fail_pending(self, reason: str | Exception) -> None:
        message = str(reason).strip() or "NapCat WebSocket 连接已关闭"
        with self._pending_lock:
            pending = list(self._pending.values())
            self._pending.clear()
        for future in pending:
            if not future.done():
                future.set_exception(NapCatApiTransportError(message))

    def _fail_one(self, echo: str, exc: Exception) -> None:
        with self._pending_lock:
            future = self._pending.pop(echo, None)
        if future is not None and not future.done():
            future.set_exception(
                NapCatApiTransportError(f"NapCat WebSocket API 发送失败: {exc}")
            )

    def _discard(
        self,
        echo: str,
        expected: concurrent.futures.Future[dict[str, Any]],
    ) -> None:
        with self._pending_lock:
            current = self._pending.get(echo)
            if current is expected:
                self._pending.pop(echo, None)
