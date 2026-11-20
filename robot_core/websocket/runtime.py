from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import threading
from collections.abc import Callable
from typing import Any

import websockets

from robot_core.notifications import EmailNotifier
from robot_core.observability import logger
from robot_core.websocket.api_transport import WebSocketApiTransport
from robot_core.websocket.services import (
    BotRuntimeHost,
    WebSocketHandshakeService,
    WebSocketReceiveLoop,
    WebSocketSendService,
    WebSocketStartupReporter,
)


log = logger.get_logger("bot")
message_log = logger.get_logger("message")


class WebSocketRuntime:
    """Bot WebSocket 生命周期运行时。

    职责：
    - 维护 asyncio loop 与 send queue。
    - 处理 WebSocket handshake。
    - 处理收包循环与线程池分发。
    - 处理线程安全发送。
    - 处理 stop/close/running 状态。
    """

    def __init__(
        self,
        host: BotRuntimeHost,
        *,
        max_workers: int = 16,
        reconnect_initial_delay: float = 3.0,
        reconnect_max_delay: float = 60.0,
        email_repeat_initial_interval: float = 60.0,
        email_notifier: EmailNotifier | None = None,
    ) -> None:
        self.host = host
        self.reconnect_initial_delay = reconnect_initial_delay
        self.reconnect_max_delay = reconnect_max_delay
        self.email_repeat_initial_interval = email_repeat_initial_interval
        self.email_notifier = email_notifier
        self.executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="robot-worker",
        )
        self.loop: asyncio.AbstractEventLoop | None = None
        self._stop_requested = threading.Event()
        self._reconnect_requested = threading.Event()
        self._alert_lock = threading.RLock()
        self._disconnect_alert_active = False
        self._disconnect_alert_stop: threading.Event | None = None
        self._disconnect_alert_thread: threading.Thread | None = None
        self._last_connect_succeeded = False
        self._active_websocket: Any | None = None
        self._running = False
        self.send_service = WebSocketSendService()
        self.api_transport = WebSocketApiTransport(self.send_service)
        bind_api_transport = getattr(self.host.reply, "bind_api_transport", None)
        if callable(bind_api_transport):
            bind_api_transport(self.api_transport)
        self.handshake_service = WebSocketHandshakeService()
        self.receive_loop = WebSocketReceiveLoop(
            host,
            self.executor,
            self._stop_requested,
            self.api_transport,
        )
        self.startup_reporter = WebSocketStartupReporter(host)

    def thread_safe_send(self, data: dict[str, Any]) -> None:
        self.send_service.thread_safe_send(data)

    async def start(self) -> None:
        self.loop = asyncio.get_running_loop()
        self._running = True
        self._reconnect_requested.clear()
        self.startup_reporter.report()
        reconnect_attempt = 0
        delay = self.reconnect_initial_delay
        while not self._stop_requested.is_set():
            try:
                if reconnect_attempt > 0:
                    message_log.error("【连接告警】正在尝试自动重连 WebSocket（第 %s 次）", reconnect_attempt)
                await self._connect_once()
                if self._stop_requested.is_set():
                    break
                reconnect_attempt += 1
                self._report_disconnect("WebSocket 接收循环结束", reconnect_attempt, delay)
            except Exception as exc:
                if self._stop_requested.is_set():
                    break
                if self._last_connect_succeeded:
                    reconnect_attempt = 0
                    delay = self.reconnect_initial_delay
                    self._last_connect_succeeded = False
                reconnect_attempt += 1
                self._report_disconnect(self._format_disconnect(exc), reconnect_attempt, delay)

            await self._sleep_before_reconnect(delay)
            delay = min(self.reconnect_max_delay, max(self.reconnect_initial_delay, delay * 2))

    async def _connect_once(self) -> None:
        assert self.loop is not None
        async with websockets.connect(self.host.ws_url, max_size=None) as websocket:
            self._active_websocket = websocket
            self._reconnect_requested.clear()
            first_event = await self.handshake_service.perform(websocket)
            self.send_service.bind(self.loop)
            send_task = asyncio.create_task(self.send_service.worker(websocket))
            self._mark_websocket_connected()
            log.info("WebSocket 连接已建立")
            try:
                if first_event is not None:
                    self.receive_loop.dispatch(first_event, self.loop)
                await self.receive_loop.run(websocket, self.loop)
            finally:
                self.send_service.unbind()
                self.api_transport.fail_pending("NapCat WebSocket 连接已关闭")
                send_task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await send_task
                self._active_websocket = None

    async def _run(self, stop_application: Callable[[], None]) -> None:
        connection = asyncio.create_task(self.start())
        try:
            await asyncio.shield(connection)
        except asyncio.CancelledError:
            log.info("收到 KeyboardInterrupt，正在停止机器人")
            await asyncio.to_thread(stop_application)
            await connection

    def run(self, stop_application: Callable[[], None]) -> None:
        try:
            asyncio.run(self._run(stop_application))
        except Exception as exc:
            log.exception("机器人运行异常: %s", exc)
        finally:
            self._running = False
            self._active_websocket = None
            self.send_service.unbind()
            self.api_transport.fail_pending("NapCat WebSocket Runtime 已停止")

    def stop_dispatch(self) -> None:
        self.receive_loop.stop_dispatch()

    def drain_events(self) -> None:
        self.executor.shutdown(wait=True, cancel_futures=True)

    def request_reconnect(self, reason: str) -> None:
        if self._stop_requested.is_set():
            return
        self._reconnect_requested.set()
        notify_status = self._begin_disconnect_alerts(reason)
        message_log.error("【连接告警】%s；%s，并准备自动重连", reason, self._notify_status_text(notify_status))
        self._close_active_websocket(wait=False, code=4000, reason="robot reconnect")

    def mark_recovered(self) -> None:
        """收到正常在线事件后，才解除本轮故障的邮件静默。"""

        with self._alert_lock:
            if not self._disconnect_alert_active:
                return
            self._disconnect_alert_active = False
            stop_event = self._disconnect_alert_stop
            self._disconnect_alert_stop = None
            self._disconnect_alert_thread = None
        if stop_event is not None:
            stop_event.set()
        notify_status = self._notify_recovered()
        message_log.info("【连接恢复】已收到正常在线事件；%s，停止断线重复提醒", self._notify_status_text(notify_status))

    def stop(self) -> None:
        self._stop_requested.set()
        self._stop_disconnect_alerts()
        self._close_active_websocket(wait=True, code=1000, reason="robot stop")

    def _stop_disconnect_alerts(self) -> None:
        with self._alert_lock:
            self._disconnect_alert_active = False
            stop_event = self._disconnect_alert_stop
            self._disconnect_alert_stop = None
            self._disconnect_alert_thread = None
        if stop_event is not None:
            stop_event.set()

    def _close_active_websocket(self, *, wait: bool, code: int, reason: str) -> None:
        websocket = self._active_websocket
        loop = self.loop
        if websocket is not None and loop is not None and loop.is_running():
            try:
                future = asyncio.run_coroutine_threadsafe(websocket.close(code=code, reason=reason), loop)
                if wait:
                    future.result(timeout=3)
            except Exception as exc:
                log.debug("关闭 WebSocket 时出现非致命异常: %s", exc)

    def _mark_websocket_connected(self) -> None:
        self._last_connect_succeeded = True

    def _report_disconnect(self, reason: str, attempt: int, delay: float) -> None:
        if self._reconnect_requested.is_set():
            reason = f"主动重连请求：{reason}"
        notify_status = self._begin_disconnect_alerts(reason)
        message_log.error(
            "【连接告警】%s；%s；%.0f 秒后自动重连（第 %s 次）",
            reason,
            self._notify_status_text(notify_status),
            delay,
            attempt,
        )
        log.warning("%s；%.0f 秒后自动重连（第 %s 次）", reason, delay, attempt)

    def _begin_disconnect_alerts(self, reason: str) -> str:
        with self._alert_lock:
            if self._disconnect_alert_active:
                return "active"
            self._disconnect_alert_active = True
            stop_event = threading.Event()
            self._disconnect_alert_stop = stop_event

        notify_status = self._notify_disconnect(reason, repeat_index=1)
        if notify_status != "unavailable":
            thread = threading.Thread(
                target=self._disconnect_alert_worker,
                args=(stop_event, reason),
                name="robot-disconnect-email-alert",
                daemon=True,
            )
            with self._alert_lock:
                if self._disconnect_alert_active and self._disconnect_alert_stop is stop_event:
                    self._disconnect_alert_thread = thread
                    thread.start()
        return notify_status

    def _disconnect_alert_worker(self, stop_event: threading.Event, first_reason: str) -> None:
        interval = self.email_repeat_initial_interval
        repeat_index = 2
        while not stop_event.wait(interval):
            with self._alert_lock:
                if not self._disconnect_alert_active or self._disconnect_alert_stop is not stop_event:
                    return
            notify_status = self._notify_disconnect(
                f"仍未恢复；首次原因：{first_reason}",
                repeat_index=repeat_index,
            )
            message_log.error(
                "【连接告警】未恢复，已按 %s 秒间隔执行第 %s 次断线邮件提醒：%s",
                f"{interval:g}",
                repeat_index,
                self._notify_status_text(notify_status),
            )
            interval *= 2
            repeat_index += 1

    def _notify_disconnect(self, reason: str, *, repeat_index: int) -> str:
        if self.email_notifier is None:
            return "unavailable"
        subject = "下线提醒"
        body = (
            f"{self.host.self_id} 已下线或 WebSocket 连接中断。\n"
            f"原因：{reason}\n"
            f"这是本轮故障的第 {repeat_index} 次下线提醒；未恢复时后续提醒间隔按 *2 递增。\n"
            "Bot 会继续自动尝试重连；邮件发送不会阻塞重连流程。"
        )
        return "sent" if self.email_notifier.send_async(subject, body) else "unavailable"

    def _notify_recovered(self) -> str:
        if self.email_notifier is None:
            return "unavailable"
        subject = "上线提醒"
        body = (
            f"{self.host.self_id} 已恢复在线，WebSocket 已重新收到正常事件。\n"
            "本轮断线告警已解除；如果之后再次断线，会重新发送下线提醒。"
        )
        return "sent" if self.email_notifier.send_async(subject, body) else "unavailable"

    def _notify_status_text(self, status: str) -> str:
        if status == "sent":
            return "已触发邮件提醒"
        if status == "active":
            return f"断线重复提醒已在运行（{self.email_repeat_initial_interval:g}s 后开始，每次间隔 *2）"
        return "邮件提醒未启用或配置不可用"

    async def _sleep_before_reconnect(self, delay: float) -> None:
        end_at = asyncio.get_running_loop().time() + delay
        while not self._stop_requested.is_set():
            remaining = end_at - asyncio.get_running_loop().time()
            if remaining <= 0:
                return
            await asyncio.sleep(min(0.5, remaining))

    @staticmethod
    def _format_disconnect(exc: Exception) -> str:
        if isinstance(exc, websockets.exceptions.ConnectionClosed):
            code = getattr(exc, "code", None)
            reason = getattr(exc, "reason", None)
            rcvd = getattr(exc, "rcvd", None)
            if code is None and rcvd is not None:
                code = getattr(rcvd, "code", None)
            if reason is None and rcvd is not None:
                reason = getattr(rcvd, "reason", None)
            return f"WebSocket 连接中断 code={code or 'unknown'} reason={reason or '-'}"
        text = str(exc).strip()
        return f"{exc.__class__.__name__}: {text}" if text else exc.__class__.__name__

    @property
    def running(self) -> bool:
        return self._running and not self._stop_requested.is_set()
