from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import json
import threading
import unittest
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock, patch

from robot_core.application.bot import Bot
from robot_core.application.services import BotPluginCoordinator
from robot_core.events import pipeline as event_pipeline
from robot_core.foundation.exceptions import CaptExceptions
from robot_core.websocket import services as websocket_services
from robot_core.websocket.api_transport import WebSocketApiTransport
from robot_core.websocket.runtime import WebSocketRuntime
from robot_core.websocket.services import WebSocketReceiveLoop, WebSocketSendService
from robot_napcat.api.client import NapCatClient
from robot_napcat.api.transport import NapCatApiTransportError, NapCatApiTransportUnavailable
from robot_napcat.message import Message
from robot_napcat.message.parser import RawEventParser


class FakeSendService:
    def __init__(self, *, ready: bool = True, accepted: bool = True) -> None:
        self.ready = ready
        self.accepted = accepted
        self.event_loop_thread = False
        self.sent: list[dict[str, Any]] = []
        self.callbacks: list[Any] = []
        self.sent_event = threading.Event()

    def in_event_loop_thread(self) -> bool:
        return self.event_loop_thread

    def thread_safe_send(self, data: dict[str, Any], *, on_error=None) -> bool:
        if not self.accepted:
            return False
        self.sent.append(data)
        self.callbacks.append(on_error)
        self.sent_event.set()
        return True


class FakeApiTransport:
    def __init__(
        self,
        *,
        available: bool = True,
        response: dict[str, Any] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.available = available
        self.response = response or {"status": "ok", "data": {}}
        self.error = error
        self.calls: list[tuple[str, dict[str, Any], int | float]] = []

    def request(
        self,
        action: str,
        params: dict[str, Any],
        *,
        timeout: int | float,
    ) -> dict[str, Any]:
        self.calls.append((action, params, timeout))
        if self.error is not None:
            raise self.error
        return self.response


class WebSocketApiTransportTests(unittest.TestCase):
    def test_request_is_resolved_by_matching_echo(self) -> None:
        send_service = FakeSendService()
        transport = WebSocketApiTransport(send_service)

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            result_future = executor.submit(
                transport.request,
                "send_group_msg",
                {"group_id": "123", "message": []},
                timeout=1,
            )
            self.assertTrue(send_service.sent_event.wait(timeout=1))
            request_data = send_service.sent[0]
            echo = request_data["echo"]

            handled = transport.resolve_raw(
                json.dumps(
                    {
                        "status": "ok",
                        "retcode": 0,
                        "data": {"message_id": 456},
                        "echo": echo,
                    }
                )
            )

            self.assertTrue(handled)
            self.assertEqual(result_future.result(timeout=1)["data"]["message_id"], 456)
            self.assertEqual(request_data["action"], "send_group_msg")
            self.assertEqual(transport.pending_count, 0)

    def test_unrelated_event_is_not_consumed(self) -> None:
        transport = WebSocketApiTransport(FakeSendService())

        handled = transport.resolve_raw(
            '{"post_type":"message","message":[{"type":"text","data":{"text":"hello"}}]}'
        )

        self.assertFalse(handled)

    def test_timeout_removes_pending_request_and_consumes_late_response(self) -> None:
        send_service = FakeSendService()
        transport = WebSocketApiTransport(send_service)

        with self.assertRaises(NapCatApiTransportError):
            transport.request("get_msg", {"message_id": "1"}, timeout=0.01)

        self.assertEqual(transport.pending_count, 0)
        echo = send_service.sent[0]["echo"]
        self.assertTrue(
            transport.resolve_raw(
                json.dumps({"status": "ok", "retcode": 0, "data": {}, "echo": echo})
            )
        )

    def test_disconnect_fails_all_pending_requests(self) -> None:
        send_service = FakeSendService()
        transport = WebSocketApiTransport(send_service)

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            result_future = executor.submit(
                transport.request,
                "get_group_info",
                {"group_id": "123"},
                timeout=5,
            )
            self.assertTrue(send_service.sent_event.wait(timeout=1))

            transport.fail_pending("connection closed")

            with self.assertRaises(NapCatApiTransportError):
                result_future.result(timeout=1)
        self.assertEqual(transport.pending_count, 0)

    def test_unavailable_or_rejected_send_can_fall_back(self) -> None:
        unavailable = WebSocketApiTransport(FakeSendService(ready=False))
        rejected = WebSocketApiTransport(FakeSendService(accepted=False))

        with self.assertRaises(NapCatApiTransportUnavailable):
            unavailable.request("get_msg", {}, timeout=1)
        with self.assertRaises(NapCatApiTransportUnavailable):
            rejected.request("get_msg", {}, timeout=1)


class NapCatClientTransportTests(unittest.TestCase):
    def test_post_prefers_websocket_transport(self) -> None:
        client = NapCatClient()
        transport = FakeApiTransport(response={"status": "ok", "data": {"message_id": 1}})
        client.bind_api_transport(transport)

        with patch.object(client, "_request_http") as request_http:
            response = client.request("/send_group_msg", {"group_id": "123"}, timeout=9)

        self.assertEqual(response["data"]["message_id"], 1)
        self.assertEqual(transport.calls, [("send_group_msg", {"group_id": "123"}, 9)])
        request_http.assert_not_called()

    def test_unavailable_websocket_falls_back_http(self) -> None:
        client = NapCatClient()
        transport = FakeApiTransport(error=NapCatApiTransportUnavailable("not submitted"))
        client.bind_api_transport(transport)
        expected = {"status": "ok", "data": {"source": "http"}}

        with patch.object(client, "_request_http", return_value=expected) as request_http:
            response = client.request("/get_msg", {"message_id": "1"})

        self.assertIs(response, expected)
        request_http.assert_called_once()

    def test_submitted_websocket_failure_does_not_retry_over_http(self) -> None:
        client = NapCatClient()
        transport = FakeApiTransport(error=NapCatApiTransportError("connection lost"))
        client.bind_api_transport(transport)

        with (
            patch.object(client, "_request_http") as request_http,
            self.assertRaises(CaptExceptions),
        ):
            client.request("/send_private_msg", {"user_id": "1"})

        request_http.assert_not_called()

    def test_get_request_remains_on_http(self) -> None:
        client = NapCatClient()
        transport = FakeApiTransport()
        client.bind_api_transport(transport)
        expected = {"status": "ok", "data": {}}

        with patch.object(client, "_request_http", return_value=expected) as request_http:
            response = client.request("/get_group_list", method="GET")

        self.assertIs(response, expected)
        self.assertEqual(transport.calls, [])
        request_http.assert_called_once()


class WebSocketSendServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_send_queue_serializes_compact_json(self) -> None:
        service = WebSocketSendService()
        service.bind(asyncio.get_running_loop())
        sent = asyncio.Event()

        class FakeWebSocket:
            data = ""

            async def send(self, data: str) -> None:
                self.data = data
                sent.set()

        websocket = FakeWebSocket()
        worker = asyncio.create_task(service.worker(websocket))
        try:
            self.assertTrue(service.ready)
            self.assertTrue(service.in_event_loop_thread())
            self.assertTrue(service.thread_safe_send({"action": "get_msg", "params": {}}))
            await asyncio.wait_for(sent.wait(), timeout=1)
            self.assertEqual(
                websocket.data,
                '{"action":"get_msg","params":{}}',
            )
        finally:
            service.unbind()
            worker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await worker


class WebSocketReceiveLoopTests(unittest.IsolatedAsyncioTestCase):
    async def test_event_queue_is_logged_while_rpc_bypasses_the_busy_worker(self) -> None:
        loop = asyncio.get_running_loop()
        stop_requested = threading.Event()
        release_worker = threading.Event()
        rpc_finished = asyncio.Event()
        send_service = FakeSendService()
        transport = WebSocketApiTransport(send_service)
        processed = []
        responses = []
        now = 10.0
        clock = SimpleNamespace(perf_counter=lambda: now)

        def execute(msg: Message) -> None:
            processed.append(msg.message_id)
            if msg.message_id == "1":
                responses.append(transport.request("get_msg", {"message_id": "7"}, timeout=2))
                loop.call_soon_threadsafe(rpc_finished.set)
                release_worker.wait()

        class TestBot(Bot):
            def __init__(self) -> None:
                self._stopping = threading.Event()
                self.event_pipeline = event_pipeline.MessageEventPipeline(
                    parser=RawEventParser(),
                    display_names=Mock(),
                    command_executor=Mock(execute=execute),
                )
                self.websocket_runtime = Mock()

        async def frames():
            yield b'{"post_type":"message","message_type":"private","message_id":2}'
            stop_requested.set()
            yield json.dumps({"status": "ok", "data": {"message_id": 7}, "echo": send_service.sent[0]["echo"]})

        with (
            patch.object(websocket_services, "time", clock),
            patch.object(event_pipeline, "time", clock),
            self.assertLogs("robot.bot", level="DEBUG") as logs,
            concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor,
        ):
            receive_loop = WebSocketReceiveLoop(TestBot(), executor, stop_requested, transport)
            try:
                receive_loop.dispatch('{"post_type":"message","message_type":"private","message_id":1}', loop)
                self.assertTrue(await asyncio.to_thread(send_service.sent_event.wait, 2))
                await receive_loop.run(SimpleNamespace(recv=frames().__anext__), loop)  # type: ignore[arg-type]
                await asyncio.wait_for(rpc_finished.wait(), timeout=2)
                self.assertEqual(responses[0]["data"], {"message_id": 7})
                self.assertEqual(processed, ["1"])
                now = 12.0
            finally:
                release_worker.set()

        self.assertEqual(processed, ["1", "2"])
        self.assertRegex(logs.output[-2], r"消息处理分段 queue=2\.000s .* total=2\.000s$")
        self.assertTrue(logs.output[-1].endswith("消息处理耗时 0.000ms"))

    async def test_api_response_is_handled_during_plugin_sync(self) -> None:
        stop_requested = threading.Event()
        sync_started = threading.Event()
        finish_sync = threading.Event()

        def slow_plugin_sync() -> None:
            sync_started.set()
            finish_sync.wait()

        class FakeHost:
            def __init__(self) -> None:
                self.received: list[str] = []

            def process_pipeline(self, raw_json: str, submitted_at: float | None = None) -> None:
                self.received.append(raw_json)

        class FakeApiTransport:
            def __init__(self) -> None:
                self.received: list[str] = []

            def resolve_raw(self, raw_message: str) -> bool:
                self.received.append(raw_message)
                return True

        class FakeWebSocket:
            async def recv(self) -> str:
                stop_requested.set()
                return '{"status":"ok","echo":"robot-rpc-test-1"}'

        host = FakeHost()
        api_transport = FakeApiTransport()
        coordinator = BotPluginCoordinator(host, "plugins", sync_interval=0.01)
        coordinator.manager = Mock()
        coordinator.manager.sync_runtime.side_effect = slow_plugin_sync
        coordinator.start()
        try:
            self.assertTrue(await asyncio.to_thread(sync_started.wait, 2))
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                receive_loop = WebSocketReceiveLoop(
                    host,
                    executor,
                    stop_requested,
                    api_transport,  # type: ignore[arg-type]
                )
                await receive_loop.run(FakeWebSocket(), asyncio.get_running_loop())  # type: ignore[arg-type]
        finally:
            finish_sync.set()
            coordinator.shutdown()

        self.assertEqual(
            api_transport.received,
            ['{"status":"ok","echo":"robot-rpc-test-1"}'],
        )
        self.assertEqual(host.received, [])


class WebSocketRuntimeBindingTests(unittest.TestCase):
    def test_runtime_binds_api_transport_to_reply(self) -> None:
        class FakeReply:
            def __init__(self) -> None:
                self.transport = None

            def bind_api_transport(self, transport) -> None:
                self.transport = transport

        @dataclass
        class FakeHost:
            reply: FakeReply
            self_id: str = "1"
            owner_id: str = "2"
            ws_url: str = "ws://127.0.0.1:3001"
            http_url: str = "http://127.0.0.1:3000"
            database_path: str = "test.sqlite3"

        host = FakeHost(reply=FakeReply())
        runtime = WebSocketRuntime(host, max_workers=1)  # type: ignore[arg-type]
        try:
            self.assertIs(host.reply.transport, runtime.api_transport)
        finally:
            runtime.executor.shutdown(wait=True, cancel_futures=True)


if __name__ == "__main__":
    unittest.main()
