from __future__ import annotations

import asyncio
import concurrent.futures
import inspect
import json
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import websockets

from robot_core.observability import logger
from robot_core.foundation.exceptions import CaptExceptions, ErrorType
from robot_core.websocket.api_transport import WebSocketApiTransport


log = logger.get_logger("bot")


class BotRuntimeHost(Protocol):
    """WebSocket 运行服务依赖的 Bot 侧能力。"""

    self_id: str
    owner_id: str
    ws_url: str
    http_url: str
    database_path: Path
    reply: Any

    def process_pipeline(self, raw_json: str, submitted_at: float | None = None) -> None:
        ...


@dataclass(slots=True)
class WebSocketSendItem:
    data: str
    on_error: Callable[[Exception], None] | None = None


class WebSocketSendService:
    """WebSocket 发送队列服务。"""

    def __init__(self) -> None:
        self.queue: asyncio.Queue[WebSocketSendItem] | None = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self._loop_thread_id: int | None = None
        self._state_lock = threading.RLock()

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        with self._state_lock:
            self.loop = loop
            self.queue = asyncio.Queue()
            self._loop_thread_id = threading.get_ident()

    def unbind(self) -> None:
        with self._state_lock:
            self.loop = None
            self.queue = None
            self._loop_thread_id = None

    @property
    def ready(self) -> bool:
        with self._state_lock:
            loop = self.loop
            return bool(loop is not None and self.queue is not None and loop.is_running() and not loop.is_closed())

    def in_event_loop_thread(self) -> bool:
        with self._state_lock:
            return self._loop_thread_id == threading.get_ident()

    async def worker(self, websocket: websockets.ClientConnection) -> None:
        with self._state_lock:
            send_queue = self.queue
        assert send_queue is not None
        while True:
            item = await send_queue.get()
            try:
                await websocket.send(item.data)
            except Exception as exc:
                log.error("WebSocket 发送失败: %s", exc)
                self._notify_error(item.on_error, exc)
            finally:
                send_queue.task_done()

    def thread_safe_send(
        self,
        data: dict[str, Any],
        *,
        on_error: Callable[[Exception], None] | None = None,
    ) -> bool:
        with self._state_lock:
            loop = self.loop
            send_queue = self.queue
            loop_thread_id = self._loop_thread_id
        if loop is None or send_queue is None or not loop.is_running() or loop.is_closed():
            log.warning("WebSocket 发送队列尚未就绪，丢弃数据: %s", data)
            return False

        try:
            item = WebSocketSendItem(
                data=json.dumps(data, ensure_ascii=False, separators=(",", ":")),
                on_error=on_error,
            )
            if loop_thread_id == threading.get_ident():
                send_queue.put_nowait(item)
            else:
                loop.call_soon_threadsafe(send_queue.put_nowait, item)
        except Exception as exc:
            self._notify_error(on_error, exc)
            return False
        return True

    @staticmethod
    def _notify_error(callback: Callable[[Exception], None] | None, exc: Exception) -> None:
        if callback is None:
            return
        try:
            callback(exc)
        except Exception:
            pass


class WebSocketHandshakeService:
    """WebSocket 首包握手服务。"""

    async def perform(self, websocket: websockets.ClientConnection) -> str | bytes | None:
        try:
            first_raw = await asyncio.wait_for(websocket.recv(), timeout=3)
        except asyncio.TimeoutError:
            log.info("WebSocket 未收到握手包，直接进入事件循环")
            return None

        try:
            first_message = json.loads(first_raw)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return first_raw

        if isinstance(first_message, dict) and first_message.get("status") == "failed":
            raise CaptExceptions.out_ep(ErrorType.Connect_Error, "WebSocket 连接失败，请检查 token")
        if isinstance(first_message, dict) and first_message.get("post_type"):
            return first_raw
        log.info("WebSocket 握手响应: %s", first_message)
        return None


class WebSocketReceiveLoop:
    """WebSocket 接收循环服务。"""

    def __init__(
        self,
        host: BotRuntimeHost,
        executor: concurrent.futures.Executor,
        stop_requested: threading.Event,
        api_transport: WebSocketApiTransport | None = None,
    ) -> None:
        self.host = host
        self.executor = executor
        self.stop_requested = stop_requested
        self.api_transport = api_transport
        self._dispatch_lock = threading.Lock()
        self._accepting_events = True

    def stop_dispatch(self) -> None:
        with self._dispatch_lock:
            self._accepting_events = False

    def dispatch(self, raw_message: str | bytes, loop: asyncio.AbstractEventLoop) -> None:
        with self._dispatch_lock:
            if self._accepting_events:
                submitted_at = time.perf_counter()
                loop.run_in_executor(self.executor, self.host.process_pipeline, raw_message, submitted_at)

    async def run(self, websocket: websockets.ClientConnection, loop: asyncio.AbstractEventLoop) -> None:
        while not self.stop_requested.is_set():
            try:
                raw_message = await asyncio.wait_for(websocket.recv(), timeout=0.5)
            except asyncio.TimeoutError:
                continue
            if self.api_transport is not None and self.api_transport.resolve_raw(raw_message):
                continue
            self.dispatch(raw_message, loop)


class WebSocketStartupReporter:
    """WebSocket Runtime 启动摘要报告服务。"""

    def __init__(self, host: BotRuntimeHost) -> None:
        self.host = host

    def report(self) -> None:
        source_file, source_line = self._reply_source()
        log.info(
            "启动机器人 self_id=%s owner=%s ws=%s http=%s db=%s reply=%s:%s",
            self.host.self_id,
            self.host.owner_id,
            self.host.ws_url.partition("?")[0],
            self.host.http_url,
            self.host.database_path,
            source_file,
            source_line,
        )

    def _reply_source(self) -> tuple[str, int | str]:
        try:
            func = self.host.reply.send_private_msg
            source_file = inspect.getsourcefile(func) or "unknown"
            source_line = inspect.getsourcelines(func)[1]
            return source_file, source_line
        except Exception:
            return "unknown", "unknown"
